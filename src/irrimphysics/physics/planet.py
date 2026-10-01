from __future__ import annotations

from dataclasses import dataclass
from math import pi, sqrt

from irrimphysics.config import ScenarioConfig
from irrimphysics.constants import G, G_EARTH, M_EARTH, R_EARTH


@dataclass(frozen=True)
class PlanetMetrics:
    gravity_m_s2: float
    gravity_earth: float
    mean_density_kg_m3: float
    escape_velocity_m_s: float
    water_depth_m: float
    basal_water_pressure_pa: float
    high_pressure_ice_screen: bool


def planet_metrics(cfg: ScenarioConfig) -> PlanetMetrics:
    p = cfg.planet
    mass = p.mass_earth * M_EARTH
    radius = p.radius_earth * R_EARTH
    gravity = G * mass / radius**2
    density = mass / ((4.0 / 3.0) * pi * radius**3)
    escape_velocity = sqrt(2.0 * G * mass / radius)
    water_mass = p.water_mass_fraction * mass
    water_depth = water_mass / (
        4.0 * pi * radius**2 * cfg.ocean_ice.water_density_kg_m3
    )
    basal_pressure = cfg.ocean_ice.water_density_kg_m3 * gravity * water_depth
    threshold = cfg.ocean_ice.high_pressure_ice_screen_gpa * 1e9
    return PlanetMetrics(
        gravity_m_s2=gravity,
        gravity_earth=gravity / G_EARTH,
        mean_density_kg_m3=density,
        escape_velocity_m_s=escape_velocity,
        water_depth_m=water_depth,
        basal_water_pressure_pa=basal_pressure,
        high_pressure_ice_screen=basal_pressure >= threshold,
    )


def rocky_radius_screen_earth(mass_earth: float) -> float:
    """First-order rocky mass-radius screen, not an interior-structure solver."""
    return mass_earth**0.27


def rocky_radius_fractional_residual(mass_earth: float, radius_earth: float) -> float:
    expected = rocky_radius_screen_earth(mass_earth)
    return (radius_earth - expected) / expected
