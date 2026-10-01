from __future__ import annotations

from dataclasses import asdict
from typing import Sequence

import numpy as np

from irrimphysics.config import ScenarioConfig
from irrimphysics.engines.vplanet_output import InteriorState
from irrimphysics.physics.ocean import subsurface_ocean_screen
from irrimphysics.physics.planet import planet_metrics
from irrimphysics.physics.stellar import StellarState


def couple_stellar_interior(
    cfg: ScenarioConfig,
    stellar: Sequence[StellarState],
    interior: Sequence[InteriorState],
) -> list[dict[str, float | bool]]:
    if not stellar:
        raise ValueError("stellar history is empty")
    if not interior:
        raise ValueError("interior history is empty")

    metrics = planet_metrics(cfg)
    int_age = np.array([x.age_yr for x in interior], dtype=float)
    int_flux = np.array([x.surface_heat_flux_w_m2 for x in interior], dtype=float)
    int_tman = np.array([x.mantle_temperature_k for x in interior], dtype=float)
    int_tcore = np.array([x.core_temperature_k for x in interior], dtype=float)
    int_rad = np.array([x.radiogenic_power_w for x in interior], dtype=float)

    rows: list[dict[str, float | bool]] = []
    for s in stellar:
        age = min(max(s.age_yr, int_age[0]), int_age[-1])
        q = float(np.interp(age, int_age, int_flux))
        ts, shell, ocean = subsurface_ocean_screen(
            s.irradiance_earth, q, metrics, cfg
        )
        rows.append(
            {
                **asdict(s),
                "internal_heat_flux_w_m2": q,
                "mantle_temperature_k": float(np.interp(age, int_age, int_tman)),
                "core_temperature_k": float(np.interp(age, int_age, int_tcore)),
                "radiogenic_power_w": float(np.interp(age, int_age, int_rad)),
                "frozen_boundary_temperature_k": ts,
                "conductive_ice_shell_m": shell,
                "subsurface_ocean_screen": ocean,
            }
        )
    return rows
