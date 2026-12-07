"""Reconcile native Photochem lower boundaries and export solved gas columns."""
from __future__ import annotations

import csv
from math import isfinite, isclose
from pathlib import Path

import numpy as np

from irrimphysics.provenance import file_provenance


def reconcile_fixed_pressures(settings: dict, vmr: dict, surface_dyn_cm2: float):
    if (not vmr or not isfinite(surface_dyn_cm2) or surface_dyn_cm2 <= 0
            or any(not isfinite(x) or x < 0 for x in vmr.values())
            or not isclose(sum(vmr.values()), 1, rel_tol=0, abs_tol=1e-6)):
        raise ValueError("Require a complete physical climate surface mixture")
    entries = settings["boundary-conditions"]
    fixed = {entry["name"]: entry for entry in entries
             if entry["lower-boundary"]["type"] == "press"}
    positive = {k for k, v in vmr.items() if v > 0}
    if len(fixed) != sum(e["lower-boundary"]["type"] == "press" for e in entries) or not positive.issubset(fixed):
        raise ValueError("Every positive climate gas must have a unique fixed-pressure chemistry boundary")
    for gas, entry in fixed.items():
        if gas not in positive:
            raise ValueError(f"Unexpected fixed-pressure chemistry gas: {gas}")
        entry["lower-boundary"]["press"] = vmr[gas] * surface_dyn_cm2


def solved_profile(*, solved, gases, eddy_cm2_s, bottom_cm, radius_m, surface_pressure_bar,
                   expected_pressure_pa, expected_temperature_k, expected_vmr, tolerances):
    keys = {"pressure_relative", "temperature_k", "vmr_absolute"}
    if set(tolerances) != keys or any(not isfinite(v) or v <= 0 for v in tolerances.values()):
        raise ValueError("Require explicit positive profile tolerances")
    p = np.asarray(solved["pressure"], dtype=float) / 10
    z = (np.asarray(solved["alt"], dtype=float)-bottom_cm) / 100
    t = np.asarray(solved["temp"], dtype=float)
    k = np.asarray(eddy_cm2_s, dtype=float) / 1e4
    x = np.asarray([solved[g] for g in gases], dtype=float)
    ps = surface_pressure_bar * 1e5
    if (not gases or len(set(gases)) != len(gases) or p.ndim != 1 or p.size < 2
            or any(a.shape != p.shape for a in (z,t,k)) or x.shape != (len(gases),p.size)
            or any(not np.isfinite(a).all() for a in (p,z,t,k,x))
            or any(np.any(a <= 0) for a in (p,z,t,k)) or np.any(np.diff(p) >= 0)
            or np.any(np.diff(z) <= 0) or np.any(x < 0)
            or not np.allclose(x.sum(axis=0),1,atol=1e-6,rtol=0)
            or not all(isfinite(v) and v > 0 for v in (ps,radius_m,expected_pressure_pa,expected_temperature_k))
            or ps <= p[0]):
        raise ValueError("Invalid or incomplete solved Photochem gas column")
    lowest = dict(zip(gases, x[:,0], strict=True))
    residuals = {"pressure_relative": abs(ps-expected_pressure_pa)/expected_pressure_pa,
                 "temperature_k": abs(t[0]-expected_temperature_k),
                 "vmr_absolute": max(abs(lowest.get(g,0)-expected_vmr.get(g,0))
                                     for g in set(lowest)|set(expected_vmr))}
    if any(residuals[k] > tolerances[k] for k in keys):
        raise ValueError(f"Photochem lower boundary differs from climate: {residuals}")
    # Native arrays are cell-centred; anchor the bottom at the supplied
    # climate temperature and native column mass pressure. The deepest
    # cell approximates surface composition/diffusion.
    return {"pressure_pa": np.r_[ps,p], "radius_m": radius_m+np.r_[0,z],
            "temperature_k": np.r_[expected_temperature_k,t],
            "kzz_m2_s": np.r_[k[0],k],
            **{f"vmr_{g}": np.r_[x[i,0],x[i]] for i,g in enumerate(gases)}}, residuals


def export_escape_profile(path: Path, **kwargs):
    fields, residuals = solved_profile(**kwargs)
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(zip(*fields.values(), strict=True))
    return {"file": file_provenance(path), "boundary_residuals": residuals,
            "levels": len(fields["pressure_pa"]),
            "limitations": ["Native gas species only; condensed particles are excluded.",
                            "Surface composition uses the deepest cell approximation.",
                            "No thermospheric extrapolation or escape calculation performed."]}
