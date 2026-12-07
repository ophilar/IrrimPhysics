"""Evaluate local monochromatic mixture tables using existing SciPy/NetCDF4.

Compatible with the Eradiate monochromatic dimension convention (w,p,t,x_M).
Absorption and molecular scattering are separate explicit data tables.
This adapter interpolates data; it is not a line-by-line spectroscopy solver.
"""
import json
from math import isfinite, prod
from pathlib import Path
from importlib.metadata import version

import numpy as np

from irrimphysics.engines.agni_column import native_thermophysical_state
from irrimphysics.engines.gas_optics import _require_coverage, load_gas_optics
from irrimphysics.provenance import file_provenance

_UNITS={
    "w":{"m":1.,"nm":1e-9,"um":1e-6,"µm":1e-6},
    "p":{"Pa":1.,"hPa":100.,"mbar":100.,"bar":1e5},
    "t":{"K":1.},
    "fraction":{"1":1.,"dimensionless":1.},
    "coefficient":{"m^-1":1.,"m-1":1.,"1/m":1.,
                   "km^-1":1e-3,"km-1":1e-3,"1/km":1e-3,
                   "cm^-1":100.,"cm-1":100.,"1/cm":100.},
}


def _factor(var, kind):
    units=getattr(var,"units",None)
    if units not in _UNITS[kind]:
        raise ValueError("Unsupported or missing table units: "+str(units))
    return _UNITS[kind][units]


def _array(var, index):
    raw=var[index]
    if np.ma.is_masked(raw):
        raise ValueError("Masked gas optical table: "+var.name)
    a=np.asarray(raw,dtype=float)
    if not np.isfinite(a).all():
        raise ValueError("Nonfinite gas optical table: "+var.name)
    return a


def _bracket(axis, values, *, max_gap=None):
    """Return a native contiguous slice containing all interpolation neighbours."""
    reverse=bool(axis[0]>axis[-1])
    asc=axis[::-1] if reverse else axis
    if len(asc)>1 and np.any(np.diff(asc)<=0):
        raise ValueError("Optical table axes must be strictly monotone")
    _require_coverage("coordinate",values,[float(asc[0]),float(asc[-1])])
    low=np.searchsorted(asc,values,side="right")-1
    high=np.searchsorted(asc,values,side="left")
    if max_gap is not None and np.any(asc[high]-asc[low]>max_gap):
        raise ValueError("Gas spectral interpolation gap exceeds requested limit")
    start,stop=int(low.min()),int(high.max())+1
    if reverse:
        return slice(len(axis)-stop,len(axis)-start)
    return slice(start,stop)


def evaluate_table(path, variable, fixed, state, names, vmr, wavelengths_m,
                   *, max_table_bytes, max_gap_nm):
    """Evaluate a single bounded slab per wavelength, in original layer order."""
    from netCDF4 import Dataset
    from scipy.interpolate import RegularGridInterpolator

    waves=np.asarray(wavelengths_m,dtype=float)
    p,t=np.asarray(state["p"],dtype=float),np.asarray(state["tmp"],dtype=float)
    if (type(max_table_bytes) is not int or max_table_bytes<=0 or not isfinite(max_gap_nm)
            or max_gap_nm<=0 or waves.ndim!=1 or not 2<=len(waves)<=4096
            or not np.isfinite(waves).all() or np.any(waves<=0) or np.any(np.diff(waves)<=0)
            or p.ndim!=1 or not 1<=len(p)<=65536 or t.shape!=p.shape
            or np.shape(vmr)!=(len(names),len(p))):
        raise ValueError("Invalid optical grid or resource limits")
    values={"p":p,"t":t,**{"x_"+name:np.asarray(vmr[i]) for i,name in enumerate(names)}}
    domain={}
    with Dataset(path,"r") as ds:
        var=ds[variable]
        dims=var.dimensions
        if (len(set(dims))!=len(dims) or not {"w","p","t"}<=set(dims)
                or any(d not in {"w","p","t"} and d not in values for d in dims)):
            raise ValueError("Require monochromatic w,p,t and declared composition axes")
        varying={d[2:] for d in dims if d.startswith("x_")}
        if set(fixed)&varying or set(fixed)|varying!=set(names):
            raise ValueError("Explicit fixed or tabulated coverage required for every native species")
        fractions={}
        for name,value in fixed.items():
            if not isfinite(value) or not 0<=value<=1:
                raise ValueError("Invalid fixed molecular fraction")
            _require_coverage(name,values["x_"+name],[value,value])
            fractions[name]=[value,value]
        axes={}
        for dim in dims:
            coord=ds[dim]
            if coord.dimensions!=(dim,) or coord.size*8>max_table_bytes:
                raise ValueError("Invalid or oversized gas coordinate axis")
            raw=_array(coord,slice(None))
            factor=_factor(coord,dim if dim in ("w","p","t") else "fraction")
            # Integer divisors avoid a one-ULP shift at decimal SI wavelengths.
            axis=raw/1e9 if dim=="w" and coord.units=="nm" else (
                raw/1e6 if dim=="w" and coord.units in ("um","µm") else raw*factor)
            if not axis.size or not np.isfinite(axis).all():
                raise ValueError("Invalid table coordinate")
            delta=np.diff(axis)
            if len(axis)>1 and not (np.all(delta>0) or np.all(delta<0)):
                raise ValueError("Require strictly monotone gas table coordinates")
            bounds=[float(axis.min()),float(axis.max())]
            if dim.startswith("x_"):
                if not 0<=bounds[0]<=bounds[1]<=1:
                    raise ValueError("Nonphysical composition axis")
                fractions[dim[2:]]=bounds
            elif bounds[0]<=0:
                raise ValueError("Nonphysical spectral or thermodynamic axis")
            axes[dim]=axis
            _require_coverage(dim,waves if dim=="w" else values[dim],bounds)
        domain={"wavelength_m":[float(axes["w"].min()),float(axes["w"].max())],
                "pressure_pa":[float(axes["p"].min()),float(axes["p"].max())],
                "temperature_k":[float(axes["t"].min()),float(axes["t"].max())],
                "mole_fractions":fractions}
        coefficient_scale=_factor(var,"coefficient")
        base={dim:_bracket(axes[dim],values[dim]) for dim in dims if dim!="w"}
        output=np.empty((len(waves),len(p)),dtype=float)
        for i,wave in enumerate(waves):
            windows={**base,"w":_bracket(axes["w"],np.array([wave]),max_gap=max_gap_nm*1e-9)}
            local=[axes[dim][windows[dim]] for dim in dims]
            # Budget for the uncompressed coefficient slab, not a total RSS cap.
            if prod(len(a) for a in local)*8>max_table_bytes:
                raise ValueError("Gas optical interpolation slab exceeds byte budget")
            data=_array(var,tuple(windows[dim] for dim in dims))*coefficient_scale
            if np.any(data<0) or not np.isfinite(data).all():
                raise ValueError("Invalid gas optical coefficient")
            query=np.column_stack([np.full(len(p),wave) if dim=="w" else values[dim] for dim in dims])
            # Singleton axes are exact-coordinate dimensions, not extrapolation.
            # Remove them before invoking the existing multidimensional interpolator.
            active=tuple(j for j,axis in enumerate(local) if len(axis)>1)
            if active:
                index=tuple(slice(None) if j in active else 0 for j in range(len(local)))
                evaluate=RegularGridInterpolator(tuple(local[j] for j in active),data[index],
                                                 method="linear",bounds_error=True)
                output[i]=evaluate(query[:,active])
            else:
                output[i]=data.item()
    if np.any(output<0) or not np.isfinite(output).all():
        raise ArithmeticError("Invalid evaluated gas coefficient")
    return output,domain


def _intersect(a,b):
    def overlap(x,y):
        bounds=[max(x[0],y[0]),min(x[1],y[1])]
        if bounds[0]>bounds[1]:
            raise ValueError("Gas optical tables have disjoint domains")
        return bounds
    return {**{key:overlap(a[key],b[key]) for key in ("pressure_pa","temperature_k","wavelength_m")},
            "mole_fractions":{key:overlap(a["mole_fractions"][key],b["mole_fractions"][key])
                              for key in a["mole_fractions"]}}


def build_gas_optics(native, plan_path, wavelengths_path, output, *, max_table_bytes, max_gap_nm):
    native,plan_path,wavelengths_path,output=map(Path,(native,plan_path,wavelengths_path,output))
    plan=json.loads(plan_path.read_text(encoding="utf-8"))
    waves=json.loads(wavelengths_path.read_text(encoding="utf-8"))
    if plan["schema"]!="irrimphysics.gas-table-plan.v1":
        raise ValueError("Require explicit monochromatic gas table plan")
    state,names,vmr=native_thermophysical_state(native)
    native_hash=file_provenance(native)["sha256"]
    datasets=[]
    arrays=[]
    domains=[]
    for key,variable in (("absorption","sigma_a"),("scattering","sigma_s")):
        entry=plan[key]
        path=plan_path.parent/entry["path"]
        evidence=file_provenance(path)
        if evidence["sha256"]!=entry["sha256"] or not entry["reference"].strip():
            raise ValueError("Gas table fingerprint or reference mismatch")
        result,domain=evaluate_table(path,variable,entry["fixed_mole_fractions"],state,names,vmr,waves,
                                      max_table_bytes=max_table_bytes,max_gap_nm=max_gap_nm)
        if file_provenance(path)["sha256"]!=evidence["sha256"]:
            raise ValueError("Gas optical table changed during evaluation")
        datasets.append({**evidence,"reference":entry["reference"]})
        arrays.append(result)
        domains.append(domain)
    if file_provenance(native)["sha256"]!=native_hash:
        raise ValueError("Native atmospheric state changed during evaluation")
    data={"schema":"irrimphysics.monochromatic-gas-optics.v1",
          "native_sha256":native_hash,"layer_order":"native file order","coefficient_units":"m^-1",
          "spectral_model":"monochromatic","extrapolated":False,"domain":_intersect(*domains),
          "provider":{"name":"SciPy/NetCDF4 monochromatic mixture table adapter",
                      "version":version("scipy")+" / "+version("netCDF4"),
                      "absorption_model":plan["absorption"]["model"],
                      "scattering_model":plan["scattering"]["model"],
                      "domain_reference":plan["domain_reference"],"datasets":datasets,
                      "plan":file_provenance(plan_path),"wavelength_grid":file_provenance(wavelengths_path),
                      "interpolation":"multilinear in physical wavelength, pressure, temperature and mole fraction",
                      "max_gap_nm":max_gap_nm,"max_table_bytes":max_table_bytes},
          "spectral":[{"wavelength_m":w,"gas_absorption_m_inv":arrays[0][i].tolist(),
                        "rayleigh_scattering_m_inv":arrays[1][i].tolist()} for i,w in enumerate(waves)]}
    # Reuse the common admission contract before publishing the completed file.
    import tempfile
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        candidate=Path(directory)/"gas.json"
        candidate.write_text(json.dumps(data,indent=2,allow_nan=False),encoding="utf-8")
        load_gas_optics(candidate,native,waves)
        with output.open("x",encoding="utf-8") as stream:
            stream.write(candidate.read_text(encoding="utf-8"))
    return data
