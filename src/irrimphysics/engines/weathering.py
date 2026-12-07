"""Reuse PACMAN's published silicate-weathering kernel at an explicit epoch."""
from __future__ import annotations

import importlib.util
from math import isfinite, pi
from pathlib import Path
import subprocess

from irrimphysics.constants import R_EARTH, YEAR_S
from irrimphysics.engines.volcanism import ATOMIC_MASS
from irrimphysics.physics.planet import planet_metrics
from irrimphysics.provenance import file_provenance, python_provenance


def weathering_inputs(cfg, state: dict) -> tuple[tuple, dict]:
    """Convert mobile water inventory into PACMAN's pressure convention."""
    names = ("age_yr", "co2_partial_pressure_pa", "surface_temperature_k",
             "mantle_temperature_k", "mobile_water_kg", "water_vapor_fraction",
             "weathering_efold_k", "fluid_co2_kg", "weathering_exponent",
             "supply_limit_co2_kg_s", "ocean_ph", "ocean_saturation",
             "plate_velocity_m_s", "mean_molar_mass_kg_mol")
    v = {name: float(state[name]) for name in names}
    if not all(isfinite(x) for x in v.values()) or not state["source"].strip():
        raise ValueError("Require finite weathering inputs and explicit physical source")
    positive = ("surface_temperature_k", "mantle_temperature_k", "weathering_efold_k",
                "mean_molar_mass_kg_mol")
    if any(v[name] <= 0 for name in positive) or any(
        v[name] < 0 for name in set(names) - set(positive) - {"ocean_ph"}
    ) or not 0 <= v["water_vapor_fraction"] <= 1:
        raise ValueError("Invalid weathering state")
    if v["surface_temperature_k"] >= 647 or state["liquid_water_confirmed"] is not True:
        raise ValueError("Require an independently qualified liquid-water surface state")
    g = planet_metrics(cfg).gravity_m_s2
    area = 4 * pi * (cfg.planet.radius_earth * R_EARTH)**2
    # PACMAN represents the entire mobile H2O inventory as equivalent
    # partial pressure; the vapor fraction separates liquid from atmosphere.
    equivalent_pressure = (v["mobile_water_kg"] * g / area
                           * v["mean_molar_mass_kg_mol"] / 0.018)
    # Native weathering code uses 1000 kg/m3 and Earth hypsometry.
    depth = v["mobile_water_kg"] * (1 - v["water_vapor_fraction"]) / (area * 1000)
    max_depth = 11400 * 9.8 / g
    args = (v["age_yr"] * YEAR_S, v["co2_partial_pressure_pa"], v["surface_temperature_k"],
            v["mantle_temperature_k"], v["water_vapor_fraction"], v["weathering_efold_k"],
            equivalent_pressure, g, v["fluid_co2_kg"], v["weathering_exponent"],
            v["supply_limit_co2_kg_s"], v["ocean_ph"], v["ocean_saturation"],
            v["plate_velocity_m_s"], v["mean_molar_mass_kg_mol"])
    return args, {"water_equivalent_pressure_pa": equivalent_pressure,
                  "native_uniform_ocean_depth_m": depth,
                  "native_max_depth_for_land_m": max_depth,
                  "native_ocean_fraction": min(1.0, (depth/max_depth)**0.25)}


def evaluate_weathering(cfg, state: dict, checkout: Path) -> dict:
    args, geometry = weathering_inputs(cfg, state)
    checkout = checkout.resolve(strict=True)
    root = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=checkout, text=True).strip()
    if Path(root).resolve() != checkout or subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=no"], cwd=checkout, text=True
    ).strip():
        raise ValueError("Require a clean PACMAN checkout")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
    source = checkout / "carbon_cycle_model.py"
    fingerprint = file_provenance(source)
    spec = importlib.util.spec_from_file_location("pacman_weathering_kernel", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rate = float(module.weathering_flux(*args))
    if not isfinite(rate) or rate < 0 or rate > float(state["supply_limit_co2_kg_s"]):
        raise ValueError("Invalid native silicate weathering rate")
    if file_provenance(source) != fingerprint:
        raise RuntimeError("Native weathering kernel changed during run")
    carbon_fraction = ATOMIC_MASS["C"] / (ATOMIC_MASS["C"] + 2 * ATOMIC_MASS["O"])
    return {"scenario": cfg.name, "state": state, "geometry": geometry,
            "native_weathering_co2_kg_s": rate, "potential_carbon_transfer_kg_s": rate * carbon_fraction,
            "engine": {"commit": commit, "kernel": fingerprint, "runtime": python_provenance()},
            "limitations": ["Earth-normalized native weathering parameterization; no unvalidated planetary area rescaling.",
                            "Native hypsometry and ocean temperature approximations are not resolved bathymetry.",
                            "Liquid surface water and tectonic/crust production inputs require qualification.",
                            "Weathering is a potential net carbon sink from the coupled fluid reservoir; not a direct atmospheric debit.",
                            "No full PACMAN trajectory or feedback solve; the native low-CO2 supply/outgassing limiter is not applied.",
                            "Do not add to the ledger without identifying the source reservoir and available carbon."]}
