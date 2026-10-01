from __future__ import annotations

from dataclasses import dataclass
from math import pi, sqrt

from irrimphysics.config import ScenarioConfig
from irrimphysics.constants import AU_M, G, M_EARTH, M_SUN, R_EARTH


@dataclass(frozen=True)
class MoonStability:
    enabled: bool
    orbital_period_days: float | None = None
    hill_radius_km: float | None = None
    moon_fraction_of_hill: float | None = None
    roche_limit_km_screen: float | None = None
    outside_roche_screen: bool | None = None
    inside_prograde_stability_screen: bool | None = None


def moon_stability_screen(cfg: ScenarioConfig) -> MoonStability:
    m = cfg.moon
    if not m.enabled:
        return MoonStability(enabled=False)

    planet_mass = cfg.planet.mass_earth * M_EARTH
    planet_radius = cfg.planet.radius_earth * R_EARTH
    star_mass = cfg.star.initial_mass_solar * M_SUN
    a_planet = cfg.planet.initial_semimajor_axis_au * AU_M
    a_moon = float(m.semimajor_axis_km) * 1000.0
    moon_mass = float(m.mass_earth) * M_EARTH

    hill = a_planet * (planet_mass / (3.0 * star_mass)) ** (1.0 / 3.0)
    period = 2.0 * pi * sqrt(a_moon**3 / (G * (planet_mass + moon_mass)))

    # Fluid Roche limit with equal-density screen. Replace with composition-dependent
    # densities when a moon composition is selected.
    roche = 2.44 * planet_radius
    fraction = a_moon / hill

    return MoonStability(
        enabled=True,
        orbital_period_days=period / 86400.0,
        hill_radius_km=hill / 1000.0,
        moon_fraction_of_hill=fraction,
        roche_limit_km_screen=roche / 1000.0,
        outside_roche_screen=a_moon > roche,
        inside_prograde_stability_screen=fraction < 0.4895,
    )
