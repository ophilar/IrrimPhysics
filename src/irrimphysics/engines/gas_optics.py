"""Admission of independently evaluated, native-state gas optics.

The provider owns the spectroscopic physics. IrrimPhysics verifies its
declared domain, provenance, spectral alignment and physical coefficients
before passing them to the existing DustPhysics rendering adapter.
"""
import json
from pathlib import Path
import numpy as np

from irrimphysics.engines.agni_column import native_thermophysical_state
from irrimphysics.provenance import file_provenance


def _require_coverage(label, values, interval):
    a=np.asarray(values,dtype=float)
    limits=np.asarray(interval,dtype=float)
    if (limits.shape!=(2,) or not np.isfinite(limits).all() or limits[0]>limits[1]
            or not a.size or not np.isfinite(a).all()
            or np.any(a<limits[0]) or np.any(a>limits[1])):
        raise ValueError(f"Gas optical provider domain does not cover {label}")


def load_gas_optics(path, native, wavelengths_m):
    """Require exact native state and verified provider data; never extrapolate.

    A provider manifest declares its validated parameter domain. Checking
    this declaration and source fingerprints is input admission, not an
    independent validation of its underlying spectroscopic model.
    """
    path=Path(path)
    data=json.loads(path.read_text(encoding="utf-8"))
    if (data["schema"]!="irrimphysics.monochromatic-gas-optics.v1"
            or data["native_sha256"]!=file_provenance(Path(native))["sha256"]
            or data["layer_order"]!="native file order"
            or data["coefficient_units"]!="m^-1"
            or data["spectral_model"]!="monochromatic"
            or data["extrapolated"] is not False):
        raise ValueError("Require non-extrapolated monochromatic gas optics for the exact native state")
    state,names,vmr=native_thermophysical_state(Path(native))
    domain=data["domain"]
    _require_coverage("pressure",state["p"],domain["pressure_pa"])
    _require_coverage("temperature",state["tmp"],domain["temperature_k"])
    _require_coverage("wavelength",wavelengths_m,domain["wavelength_m"])
    fractions=domain["mole_fractions"]
    if set(fractions)!=set(names):
        raise ValueError("Gas provider domain must explicitly cover every native species")
    for i,name in enumerate(names):
        bounds=fractions[name]
        if len(bounds)!=2 or not 0<=bounds[0]<=bounds[1]<=1:
            raise ValueError("Invalid provider mole-fraction range: "+name)
        _require_coverage(name,vmr[i],bounds)
    provider=data["provider"]
    if not all(isinstance(provider[k],str) and provider[k].strip()
               for k in ("name","version","absorption_model","scattering_model","domain_reference")):
        raise ValueError("Require named optical methods and domain reference")
    if not provider["datasets"]:
        raise ValueError("Require explicit spectroscopic data provenance")
    verified=[]
    for item in provider["datasets"]:
        if not isinstance(item["reference"],str) or not item["reference"].strip():
            raise ValueError("Require a source data reference")
        evidence=file_provenance(path.parent/item["path"])
        if evidence["sha256"]!=item["sha256"]:
            raise ValueError("Gas optical dataset fingerprint mismatch")
        verified.append({**evidence,"reference":item["reference"]})
    rows=data["spectral"]
    waves=np.asarray(wavelengths_m,dtype=float)
    if (waves.ndim!=1 or not 2<=len(waves)<=4096 or np.any(waves<=0)
            or not np.isfinite(waves).all() or np.any(np.diff(waves)<=0)
            or [row["wavelength_m"] for row in rows]!=waves.tolist()):
        raise ValueError("Gas optics must match exact requested wavelength nodes")
    for row in rows:
        if set(row)!={"wavelength_m","gas_absorption_m_inv","rayleigh_scattering_m_inv"}:
            raise ValueError("Unexpected gas optical coefficient field")
        for key in ("gas_absorption_m_inv","rayleigh_scattering_m_inv"):
            a=np.asarray(row[key],dtype=float)
            if a.shape!=state["p"].shape or not np.isfinite(a).all() or np.any(a<0):
                raise ValueError("Invalid native-layer gas coefficient: "+key)
    return rows, {"input":file_provenance(path),"provider":{**provider,"datasets":verified},
                  "domain":domain,"scope":"Declared provider domain and data admission; not independent spectroscopic or polarization validation"}
