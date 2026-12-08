"""Composition-dependent native ZEPHYRUS escape at a physical epoch."""
from __future__ import annotations

import csv
from dataclasses import asdict
from importlib.metadata import version
import json
from math import isfinite, isclose
from pathlib import Path

import numpy as np

from irrimphysics.constants import M_EARTH, R_EARTH, S0, YEAR_S
from irrimphysics.engines.xuv_escape import forcing_grid, load_xuv_history
from irrimphysics.provenance import file_provenance, python_provenance
from irrimphysics.physics.stellar import sample_stellar_state
from irrimphysics.physics.reservoirs import relative_inventory_residual


def read_profile(path: Path) -> tuple[dict, dict]:
    """Read an explicit, full gas composition and structure in SI units."""
    fields = ("pressure_pa", "radius_m", "temperature_k", "kzz_m2_s")
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        names = reader.fieldnames or []
        gases = [n for n in names if n.startswith("vmr_")]
        if (len(set(names)) != len(names) or not gases
                or set(names) != set(fields) | set(gases) or any(n == "vmr_" for n in gases)):
            raise ValueError("Require SI structural columns and explicit vmr_<formula> columns")
        rows = np.array([[float(row[n]) for n in (*fields, *gases)] for row in reader])
    if rows.ndim != 2 or len(rows) < 3 or not np.isfinite(rows).all():
        raise ValueError("Require at least three finite atmospheric levels")
    p, r, t, k = rows[:, :4].T
    if (np.any(p <= 0) or np.any(r <= 0) or np.any(t <= 0) or np.any(k <= 0)
            or np.any(np.diff(p) >= 0) or np.any(np.diff(r) <= 0)):
        raise ValueError("Invalid atmospheric pressure, radius, temperature or diffusion profile")
    x = rows[:, 4:]
    if np.any((x < 0) | (x > 1)) or not np.allclose(x.sum(axis=1), 1, atol=1e-6, rtol=0):
        raise ValueError("Gas VMRs must describe a complete composition at every level")
    return dict(p=p, r=r, T=t, kzz=k), {n[4:]: x[:, i] for i, n in enumerate(gases)}


def check_elemental_rates(total: float, rates: dict[str, float]) -> float:
    """Check numerical closure independently of the selected escape branch."""
    if (not isfinite(total) or total < 0 or not rates
            or any(not isfinite(v) or v < 0 for v in rates.values())):
        raise ValueError("Invalid native escape rates")
    residual,closed=relative_inventory_residual(rates.values(),(total,),relative=1e-6)
    if not closed:
        raise ValueError("Native elemental escape rates do not close")
    return float(residual)


def dispatch_epoch(cfg, stellar, *, age_yr: float, profile_path: Path,
                   xuv_path: Path, settings_path: Path,
                   profile_source: str, xuv_source: str,
                   equilibrium_temperature_k: float, interior_flux_w_m2: float,
                   opacity_m2_kg: float,
                   expected_boundary: dict | None = None) -> dict:
    from zephyrus import DispatchSettings, EscapeInputs, dispatch
    from zephyrus.composition import species_mass_amu
    from zephyrus.constants import amu
    from zephyrus.profiles import Profile

    if (not profile_source.strip() or not xuv_source.strip()
            or any(not isfinite(v) or v <= 0 for v in
                   (equilibrium_temperature_k, interior_flux_w_m2, opacity_m2_kg))
            or not isfinite(age_yr) or age_yr < 0):
        raise ValueError("Require explicit physical forcing and input sources")
    native, vmr = read_profile(profile_path)
    rp = cfg.planet.radius_earth * R_EARTH
    mp = cfg.planet.mass_earth * M_EARTH
    if not isclose(float(native["r"][0]), rp, rel_tol=1e-6):
        raise ValueError("Profile must start at the scenario's planetary radius")
    pressure_tolerance = 1e-6 if expected_boundary is None else float(expected_boundary["pressure_relative_tolerance"])
    if not isfinite(pressure_tolerance) or not 0 < pressure_tolerance < 1:
        raise ValueError("Invalid relative escape boundary pressure tolerance")
    if abs(float(native["p"][0]) / (cfg.atmosphere.surface_pressure_bar * 1e5) - 1) > pressure_tolerance:
        raise ValueError("Profile must start at the scenario's surface pressure")
    if expected_boundary is not None:
        temperature = float(expected_boundary["temperature_k"])
        composition = expected_boundary["vmr"]
        t_tol = float(expected_boundary["temperature_tolerance_k"])
        x_tol = float(expected_boundary["vmr_tolerance"])
        if (not all(isfinite(v) and v > 0 for v in (temperature, t_tol, x_tol))
                or abs(float(native["T"][0])-temperature) > t_tol):
            raise ValueError("Escape profile temperature inconsistent with climate boundary")
        if any(abs((float(vmr[k][0]) if k in vmr else 0.0)-composition.get(k, 0.0)) > x_tol
               for k in set(vmr) | set(composition)):
            raise ValueError("Escape profile composition inconsistent with climate boundary")
    mmw = sum(species_mass_amu(name) * x for name, x in vmr.items()) * amu
    profile = Profile(**native, vmr=vmr, mmw=mmw)
    profile.validate()

    xages, lx = load_xuv_history(xuv_path)
    if not xages[0] <= age_yr <= xages[-1]:
        raise ValueError("Epoch outside supplied XUV history")
    # Add the epoch to both the merged grid and the native forcing calculation.
    ages = np.union1d(xages, [age_yr])
    grid, mass, orbit, flux = forcing_grid(stellar, ages, np.interp(ages, xages, lx))
    i = int(np.searchsorted(grid, age_yr))
    bolometric = sample_stellar_state(stellar, age_yr).irradiance_earth * S0
    options = json.loads(settings_path.read_text(encoding="utf-8"))
    if not isinstance(options, dict) or not {"T_exo_mode", "efficiency", "base_method",
                                              "base_out_of_range", "P_photo"}.issubset(options):
        raise ValueError("Specify native thermosphere, efficiency and wind-base settings")
    if options["T_exo_mode"] == "prescribed" and "T_exo_value" not in options:
        raise ValueError("Prescribed exobase temperature must be explicit")
    settings = DispatchSettings(**options)
    settings.validate()
    result = dispatch(EscapeInputs(
        M_p=mp, R_p=rp, M_star=float(mass[i]), a=float(orbit[i]), e=cfg.planet.eccentricity,
        T_eq=equilibrium_temperature_k, F_xuv=float(flux[i]), F_bol=bolometric,
        F_int=interior_flux_w_m2, kappa_photo=opacity_m2_kg, profile=profile,
        settings=settings, age=age_yr * YEAR_S,
        atm_converged=True if expected_boundary is not None else None,
    ))
    rates = {name: float(rate) for name, rate in result.per_species.items()}
    total = float(result.mdot)
    residual = check_elemental_rates(total, rates)
    # Do not silently remove native flags. Full raw diagnostics can contain
    # infinity for disabled competing branches; retain the flags and verdict.
    return {
        "scenario": cfg.name, "age_yr": age_yr,
        "engine_version": version("fwl-zephyrus"), "runtime": python_provenance(),
        "profile_source": profile_source, "xuv_source": xuv_source,
        "inputs": {name: file_provenance(path) for name, path in
                   {"profile": profile_path, "xuv": xuv_path, "settings": settings_path}.items()},
        "physical_scenario": cfg.model_dump(),
        "forcing": {"stellar_mass_kg": float(mass[i]), "semimajor_axis_m": float(orbit[i]),
                    "xuv_w_m2": float(flux[i]), "bolometric_w_m2": bolometric,
                    "equilibrium_temperature_k": equilibrium_temperature_k,
                    "interior_flux_w_m2": interior_flux_w_m2, "opacity_m2_kg": opacity_m2_kg},
        "native_settings": asdict(settings), "regime": result.regime, "rate_branch": result.rate_branch,
        "total_escape_kg_s": total, "element_escape_kg_s": rates, "element_closure_kg_s": residual,
        "flags": result.flags,
        "boundary_pressure_relative_tolerance": pressure_tolerance,
        "limitations": ["Single-epoch native dispatch; no reservoir or atmospheric evolution is integrated.",
                        "Supplied full gas profile and thermospheric conditions are candidate inputs.",
                        "Surface pressure and radius are checked; composition and climate convergence need independent evidence.",
                        "Native model flags may indicate clamping or approximations requiring further qualification.",
                        "Elemental rate closure is numerical, not an independent physical validation.",
                        "Nonthermal loss and replenishment are excluded."],
    }
