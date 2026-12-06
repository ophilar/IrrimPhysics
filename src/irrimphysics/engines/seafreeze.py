"""Pure-water equilibrium phase diagnostic using SeaFreeze."""

from __future__ import annotations

from importlib.metadata import version
from math import isfinite

import numpy as np

from irrimphysics.config import ScenarioConfig
from irrimphysics.physics.planet import planet_metrics


def water_phase(pressure_mpa: float, temperature_k: float) -> dict:
    """Identify the equilibrium phase among SeaFreeze's supported phases."""
    if not (
        isfinite(pressure_mpa) and pressure_mpa >= 0
        and isfinite(temperature_k) and temperature_k > 0
    ):
        raise ValueError("Require finite nonnegative pressure and positive temperature")

    from seafreeze import seafreeze as sf

    points = np.empty(1, dtype=object)
    points[0] = (pressure_mpa, temperature_k)
    phase_number = float(sf.whichphase(points)[0])
    if not isfinite(phase_number):
        raise ValueError("Condition outside SeaFreeze supported phase parametrizations")
    phase = int(phase_number)
    return {
        "engine": "SeaFreeze",
        "engine_version": version("SeaFreeze"),
        "pressure_mpa": pressure_mpa,
        "temperature_k": temperature_k,
        "phase_number": phase,
        "phase": sf.phasenum2phase(phase),
        "liquid": phase == 0,
    }


def basal_water_phase(cfg: ScenarioConfig, *, temperature_k: float) -> dict:
    """Evaluate the approximate basal pressure at an explicitly supplied temperature."""
    if cfg.planet.water_mass_fraction <= 0:
        raise ValueError("Scenario has no water inventory")
    metrics = planet_metrics(cfg)
    # Constant-density, constant-gravity global water layer plus surface load.
    pressure_mpa = metrics.basal_water_pressure_pa / 1e6 + cfg.atmosphere.surface_pressure_bar / 10
    return {
        **water_phase(pressure_mpa, temperature_k),
        "scenario": cfg.name,
        "limitations": [
            "Global constant-density, constant-gravity water layer; surface atmospheric load included.",
            "Pure-water equilibrium among supported phases, not a complete ocean profile.",
            "Temperature is supplied, not inferred; salinity and ice convection are not solved.",
        ],
    }


def compare_rows_water_profile(profile: dict[str, np.ndarray]) -> dict:
    """Compare ROWS water/ice labels at the native pressure-temperature nodes.

    Restrict exact phase comparisons to the shared Ih, II, III, V, VI and
    liquid labels. Higher-pressure phases are outside this comparison contract.
    """
    radius = np.asarray(profile["radius_m"], dtype=float)
    pressure = np.asarray(profile["pressure_pa"], dtype=float)
    temperature = np.asarray(profile["temperature_k"], dtype=float)
    material = np.asarray(profile["material_id"], dtype=float)
    if (
        radius.ndim != 1 or not radius.size
        or any(a.shape != radius.shape for a in (pressure, temperature, material))
        or not all(np.isfinite(a).all() for a in (radius, pressure, temperature, material))
        or np.any(radius < 0) or np.any(pressure < 0) or np.any(temperature <= 0)
        or np.any(material != np.trunc(material))
    ):
        raise ValueError("Invalid ROWS radial profile")
    water = np.flatnonzero(material <= 0)
    if not water.size:
        raise ValueError("ROWS profile contains no water/ice nodes")

    from seafreeze import seafreeze as sf

    points = np.empty(water.size, dtype=object)
    for i, node in enumerate(water):
        points[i] = (pressure[node] / 1e6, temperature[node])
    phases = np.asarray(sf.whichphase(points), dtype=float)
    shared = {0, 1, 2, 3, 5, 6}
    records = []
    counts = dict.fromkeys(("agree", "disagree", "outside_common_phases", "outside_eos_domain"), 0)
    for node, phase in zip(water, phases, strict=True):
        rows_phase = -int(material[node])
        if not np.isfinite(phase):
            status = "outside_eos_domain"
            sf_phase = None
        else:
            sf_phase = int(phase)
            if rows_phase not in shared or sf_phase not in shared:
                status = "outside_common_phases"
            else:
                status = "agree" if rows_phase == sf_phase else "disagree"
        counts[status] += 1
        records.append({
            "radius_m": float(radius[node]),
            "depth_m": float(radius[-1] - radius[node]),
            "pressure_mpa": float(pressure[node] / 1e6),
            "temperature_k": float(temperature[node]),
            "rows_phase_number": rows_phase,
            "seafreeze_phase_number": sf_phase,
            "status": status,
        })
    comparable = counts["agree"] + counts["disagree"]
    return {
        "engine_version": version("SeaFreeze"),
        "rows_water_nodes": int(water.size),
        "counts": counts,
        "comparable_fraction": comparable / water.size,
        "agreement_fraction": counts["agree"] / comparable if comparable else None,
        "rows_surface_boundary": {
            "pressure_mpa": float(pressure[-1] / 1e6),
            "temperature_k": float(temperature[-1]),
        },
        "nodes": records,
        "limitations": [
            "Static ROWS native boundary; not the scenario's evolving thermal boundary.",
            "SeaFreeze default pure-water EOS; salinity is not represented.",
            "Agreement only among common phase labels; VII/X and EOS gaps are explicit.",
            "Point counts are not volume or mass fractions; no independent thermal evolution is solved.",
        ],
    }
