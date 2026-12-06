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
