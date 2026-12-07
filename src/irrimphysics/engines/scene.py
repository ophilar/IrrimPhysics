"""Export physical input to the sole renderer owned by DustPhysics."""
import json
from math import isfinite
from pathlib import Path

from irrimphysics.config import load_scenario
from irrimphysics.constants import R_EARTH
from irrimphysics.provenance import file_provenance


def export_planet_scene(scenario, epoch, profile, optics, output, *, agni_native=None,
                        radial_cells=None, max_radial_error=None, gas_optics=None,
                        stellar_spectrum=None, stellar_max_gap_nm=None):
    """Bind the simulated scenario radius and explicitly supplied optical state.

    Spectral gas optics and particle densities are inputs, never inferred from
    broadband climate albedo or fabricated from missing atmospheric data.
    DustPhysics owns native scene validation and rendering.
    """
    scenario, epoch, profile, optics, output = map(Path,(scenario,epoch,profile,optics,output))
    cfg = load_scenario(scenario)
    state = json.loads(profile.read_text(encoding="utf-8"))
    particles = json.loads(optics.read_text(encoding="utf-8"))
    if particles["schema"] != "dustphysics.aerosol-optics.v1":
        raise ValueError("Require the canonical DustPhysics aerosol optics contract")
    radius = cfg.planet.radius_earth*R_EARTH
    native_geometry = None
    gas_evidence = None
    stellar_evidence = None
    if stellar_spectrum is not None:
        from irrimphysics.physics.stellar import sample_native_stellar_spectrum
        values,stellar_evidence=sample_native_stellar_spectrum(stellar_spectrum,
            json.loads(epoch.read_text(encoding="utf-8")),
            [row["wavelength_m"] for row in state["spectral"]],max_gap_nm=stellar_max_gap_nm)
        for row,value in zip(state["spectral"],values,strict=True):
            if "stellar_irradiance_w_m2_m" in row:
                raise ValueError("Native stellar spectrum and explicit irradiance cannot both be supplied")
            row["stellar_irradiance_w_m2_m"]=value
    elif stellar_max_gap_nm is not None:
        raise ValueError("Stellar gap budget requires the native stellar spectrum")
    if gas_optics is not None:
        if agni_native is None:
            raise ValueError("Gas provider data requires the exact native AGNI file")
        from irrimphysics.engines.gas_optics import load_gas_optics
        rows, gas_evidence = load_gas_optics(gas_optics,agni_native,
                            [row["wavelength_m"] for row in state["spectral"]])
        for illumination, gas in zip(state["spectral"],rows,strict=True):
            if set(illumination)!={"wavelength_m","surface_reflectance","stellar_irradiance_w_m2_m"}:
                raise ValueError("Provider mode requires separate illumination/surface fields only")
            illumination.update(gas)
    if agni_native is not None:
        state, native_geometry = native_agni_profile(state, Path(agni_native), radius=radius,
                    radial_cells=radial_cells, max_radial_error=max_radial_error)
    elif radial_cells is not None or max_radial_error is not None:
        raise ValueError("Native remap options require --agni-native")
    fields = {"outer_altitude_m","particle_density_kg_m3","spectral",
              "stellar_direction","camera","angular","sources"}
    if set(state) != fields or not isinstance(state["sources"],dict) or not state["sources"]:
        raise ValueError("Require explicit scene fields and physical source paths")
    sources = {}
    for name,path in state["sources"].items():
        actual = (profile.parent / path).resolve(strict=True)
        sources[name] = file_provenance(actual)
    altitude = state.pop("outer_altitude_m")
    if not isfinite(altitude) or altitude<=0 or not isfinite(radius+altitude):
        raise ValueError("Require positive atmosphere top altitude")
    if [r["wavelength_m"] for r in state["spectral"]] != [r["wavelength_m"] for r in particles["spectral"]]:
        raise ValueError("Require exact physical and particle wavelength alignment")
    state.pop("sources")
    inputs = {k:file_provenance(v) for k,v in (("scenario",scenario),("epoch",epoch),
                                              ("profile",profile),("optics",optics))}
    report = {"schema":"dustphysics.spherical-scene.v1",
              "radius_m":radius,"outer_radius_m":radius+altitude,
              **state,"optics_sha256":inputs["optics"]["sha256"],
              "provenance":{"inputs":inputs,"physical_sources":sources},
              "epoch":json.loads(epoch.read_text(encoding="utf-8"))}
    if native_geometry is not None:
        report["provenance"]["agni_radial_remap"] = native_geometry
    if gas_evidence is not None:
        report["provenance"]["gas_optics"] = gas_evidence
    if stellar_evidence is not None:
        report["provenance"]["stellar_spectrum"] = stellar_evidence
    with output.open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
    return report


def conservative_radial_field(native_edges, values, uniform_edges):
    """Conserve radial column integrals, with a quantified cumulative error.

    Input is piecewise constant per native layer. The maximum cumulative
    error is attained at a breakpoint of either reconstruction.
    This does not assert conservation of spherical shell volume integrals
    or all oblique optical paths.
    """
    import numpy as np
    edges, values, target = (np.asarray(x, dtype=float) for x in
                              (native_edges, values, uniform_edges))
    if (edges.ndim != 1 or target.ndim != 1 or len(edges)<2 or len(target)<2
            or values.shape != (len(edges)-1,)
            or not all(np.isfinite(x).all() for x in (edges, values, target))
            or np.any(values<0) or np.any(np.diff(edges)<=0) or np.any(np.diff(target)<=0)
            or target[0]!=edges[0] or target[-1]!=edges[-1]):
        raise ValueError("Invalid aligned radial layer grid")
    integral = np.r_[0.,np.cumsum(values*np.diff(edges))]
    if not np.isfinite(integral).all():
        raise ArithmeticError("Nonrepresentable native column integral")
    mapped = np.diff(np.interp(target,edges,integral))/np.diff(target)
    cumulative = np.r_[0.,np.cumsum(mapped*np.diff(target))]
    knots = np.union1d(edges,target)
    residual = float(np.max(np.abs(np.interp(knots,edges,integral)-
                                   np.interp(knots,target,cumulative))))
    total = float(integral[-1])
    if not np.isfinite(mapped).all() or np.any(mapped<0) or not isfinite(residual):
        raise ArithmeticError("Nonrepresentable radial remap")
    return mapped, residual/total if total else 0.


def native_agni_profile(state, native, *, radius, radial_cells, max_radial_error):
    """Read a converged native dust column and explicitly supplied gas optics."""
    import numpy as np
    from netCDF4 import Dataset
    from irrimphysics.engines.aerosol import read_agni_dust

    if (type(radial_cells) is not int or not 1<=radial_cells<=65536 or
            max_radial_error is None or not isfinite(max_radial_error)
            or not 0<=max_radial_error<1):
        raise ValueError("Require explicit native radial resolution and cumulative error budget")
    fields = {"agni_sha256","spectral","stellar_direction","camera","angular","sources"}
    if set(state)!=fields:
        raise ValueError("Native optical profile must bind exact AGNI file and native-order gas fields")
    provenance = file_provenance(native)
    if state["agni_sha256"] != provenance["sha256"]:
        raise ValueError("Native optical profile does not match AGNI file")
    dust = read_agni_dust(native,None)["aer_mmr"]
    with Dataset(native) as ds:
        def array(name):
            a = ds[name][...]
            if np.ma.is_masked(a):
                raise ValueError("Masked native AGNI field: "+name)
            return np.asarray(a)
        if any(array(k).item() not in (b"y","y") for k in ("solved","converged")):
            raise ValueError("Require a converged native AGNI solution")
        edges, centers, dry = (array(k) for k in ("rl","r","density"))
        mmr = ds["aer_mmr"]
        all_mmr = np.moveaxis(array("aer_mmr"),mmr.dimensions.index("naeros"),0)
        if all_mmr.shape[0]!=1:
            raise ValueError("Single-population renderer requires a dust-only native aerosol column")
    if (edges.ndim!=1 or dust.ndim!=1 or dry.shape!=dust.shape or centers.shape!=dust.shape
            or len(edges)!=len(dust)+1 or not all(np.isfinite(x).all() for x in (edges,centers,dry,dust))
            or np.any(dry<=0) or np.any(dust<0)):
        raise ValueError("Invalid native atmospheric layer geometry or density")
    reverse = bool(np.all(np.diff(edges)<0))
    if reverse:
        edges,centers,dry,dust=(x[::-1] for x in (edges,centers,dry,dust))
    if (np.any(np.diff(edges)<=0) or np.any(centers<=edges[:-1])
            or np.any(centers>=edges[1:]) or not np.isclose(edges[0],radius,rtol=0,atol=1e-3)):
        raise ValueError("Native AGNI layer interfaces do not match scenario radius")
    # Anchor relative heights to the exact native surface; retain native radii in evidence.
    altitudes=edges-edges[0]
    target=np.linspace(0.,float(altitudes[-1]),radial_cells+1)
    errors={}
    def remap(name,values):
        mapped,error=conservative_radial_field(altitudes,values,target)
        if error>max_radial_error:
            raise ValueError("Radial cumulative integral error exceeds budget: "+name)
        errors[name]=error
        return mapped.tolist()
    result={k:state[k] for k in ("stellar_direction","camera","angular","sources")}
    result["outer_altitude_m"]=float(altitudes[-1])
    result["particle_density_kg_m3"]=remap("dust",dry*dust)
    result["spectral"]=[]
    for i,row in enumerate(state["spectral"]):
        row=dict(row)
        for name in ("gas_absorption_m_inv","rayleigh_scattering_m_inv"):
            values=np.asarray(row[name],dtype=float)
            row[name]=remap(f"{i}:{name}",values[::-1] if reverse else values)
        result["spectral"].append(row)
    return result, {"native":provenance,"native_radius_edges_m":edges.tolist(),
                    "native_layer_order_reversed":reverse,"radial_cells":radial_cells,
                    "maximum_allowed_relative_cumulative_error":max_radial_error,
                    "maximum_observed_relative_cumulative_error":max(errors.values()),
                    "field_relative_cumulative_errors":errors,
                    "scope":"Radial column integral preservation; piecewise-constant reconstruction, not oblique-path convergence"}
