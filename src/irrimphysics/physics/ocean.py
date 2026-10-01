from __future__ import annotations

from math import log

from irrimphysics.config import ScenarioConfig
from irrimphysics.constants import SIGMA, S0
from irrimphysics.physics.planet import PlanetMetrics


def frozen_boundary_temperature_k(
    irradiance_earth: float,
    internal_heat_flux_w_m2: float,
    cfg: ScenarioConfig,
) -> float:
    absorbed = (
        S0 * irradiance_earth * (1.0 - cfg.ocean_ice.frozen_albedo) / 4.0
    )
    return ((absorbed + max(0.0, internal_heat_flux_w_m2)) / SIGMA) ** 0.25


def conductive_ice_shell_m(
    surface_temperature_k: float,
    internal_heat_flux_w_m2: float,
    cfg: ScenarioConfig,
) -> float:
    basal = cfg.ocean_ice.basal_melting_temperature_k
    if surface_temperature_k >= basal:
        return 0.0
    if internal_heat_flux_w_m2 <= 0:
        return float("inf")
    return (
        cfg.ocean_ice.ice_conductivity_coefficient_w_m
        * log(basal / max(surface_temperature_k, 1.0))
        / internal_heat_flux_w_m2
    )


def subsurface_ocean_screen(
    irradiance_earth: float,
    internal_heat_flux_w_m2: float,
    metrics: PlanetMetrics,
    cfg: ScenarioConfig,
) -> tuple[float, float, bool]:
    ts = frozen_boundary_temperature_k(irradiance_earth, internal_heat_flux_w_m2, cfg)
    shell = conductive_ice_shell_m(ts, internal_heat_flux_w_m2, cfg)
    possible = (not metrics.high_pressure_ice_screen) and shell < metrics.water_depth_m
    return ts, shell, possible
