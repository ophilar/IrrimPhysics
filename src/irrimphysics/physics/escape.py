from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, pi
from typing import Sequence

from irrimphysics.config import ScenarioConfig
from irrimphysics.constants import AU_M, G, K_B, M_EARTH, M_SUN, R_EARTH
from irrimphysics.physics.planet import planet_metrics
from irrimphysics.physics.stellar import StellarState

AMU = 1.66053906660e-27


@dataclass(frozen=True)
class JeansScreen:
    species: str
    exobase_temperature_k: float
    jeans_parameter: float


def jeans_parameter(
    cfg: ScenarioConfig,
    molecular_mass_amu: float,
    exobase_temperature_k: float,
) -> float:
    """Dimensionless thermal escape screen at one planetary radius.

    This is not an XUV/hydrodynamic escape model. It is a cheap preflight check.
    """
    mass = cfg.planet.mass_earth * M_EARTH
    radius = cfg.planet.radius_earth * R_EARTH
    particle_mass = molecular_mass_amu * AMU
    return G * mass * particle_mass / (K_B * exobase_temperature_k * radius)


def atmosphere_jeans_screens(
    cfg: ScenarioConfig, exobase_temperature_k: float = 1000.0
) -> list[JeansScreen]:
    masses = {"H2": 2.016, "H2O": 18.015, "N2": 28.014, "O2": 31.998, "CO2": 44.01}
    return [
        JeansScreen(k, exobase_temperature_k, jeans_parameter(cfg, v, exobase_temperature_k))
        for k, v in masses.items()
        if k in cfg.atmosphere.dry_vmr or k in {"H2", "H2O"}
    ]


def atmosphere_mass_screen(cfg: ScenarioConfig) -> float:
    """Thin hydrostatic atmosphere inventory at fixed surface gravity."""
    radius = cfg.planet.radius_earth * R_EARTH
    return 4 * pi * radius**2 * cfg.atmosphere.surface_pressure_bar * 1e5 / planet_metrics(cfg).gravity_m_s2


def wind_erosion_screen(cfg: ScenarioConfig, stellar: Sequence[StellarState],
                        *, entrainment_efficiencies: Sequence[float]) -> dict:
    """Integrate Ramirez & Kaltenegger (2016), Eq. 4, on the adiabatic orbit.

    Initial pressure is a screening assumption at the first supplied epoch.
    Integrate alpha/2 * (R/a)^2 * (-dM_star) analytically using a*M_star
    constant; do not estimate instantaneous mass-loss rates by differencing
    stellar ages. All stellar mass loss is treated as an isotropic wind.
    """
    efficiencies = sorted(set(entrainment_efficiencies))
    if (len(stellar) < 2 or not efficiencies
            or any(not isfinite(a) or not 0 <= a <= 1 for a in efficiencies)):
        raise ValueError("Require a stellar history and explicit efficiencies between zero and one")
    initial = stellar[0]
    if any(not isfinite(s.age_yr) or s.age_yr < 0
           or not isfinite(s.mass_solar) or s.mass_solar <= 0
           or not isfinite(s.semimajor_axis_au) or s.semimajor_axis_au <= 0
           for s in stellar):
        raise ValueError("Invalid stellar mass/orbit history")
    if any(b.age_yr < a.age_yr or b.mass_solar > a.mass_solar
           or (b.age_yr == a.age_yr and b.mass_solar != a.mass_solar)
           for a, b in zip(stellar, stellar[1:])):
        raise ValueError("Wind screen requires nonincreasing stellar mass and ordered ages")
    orbit_constant = initial.semimajor_axis_au * initial.mass_solar
    if any(abs(s.semimajor_axis_au * s.mass_solar / orbit_constant - 1) > 1e-10
           for s in stellar):
        raise ValueError("Wind screen requires the native adiabatic mass-loss orbit")

    radius = cfg.planet.radius_earth * R_EARTH
    atmosphere_mass = atmosphere_mass_screen(cfg)
    # m^2 dm integral with dimensionless solar masses and a in AU.
    scale = M_SUN * (radius / (orbit_constant * AU_M))**2 / 6
    m0 = initial.mass_solar
    histories = []
    for alpha in efficiencies:
        nodes = []
        for s in stellar:
            m = s.mass_solar
            potential = alpha * scale * (m0 - m) * (m0*m0 + m0*m + m*m)
            lost = min(atmosphere_mass, potential)
            remaining = atmosphere_mass - lost
            nodes.append({"age_yr": s.age_yr, "potential_entrained_mass_kg": potential,
                          "remaining_atmosphere_kg": remaining,
                          "remaining_pressure_bar": cfg.atmosphere.surface_pressure_bar * remaining / atmosphere_mass})
        histories.append({"entrainment_efficiency": alpha, "final": nodes[-1],
                          "lost_fraction": 1 - nodes[-1]["remaining_atmosphere_kg"] / atmosphere_mass,
                          "history": nodes})
    return {"model": "Ramirez and Kaltenegger (2016), equation 4",
            "source": "https://doi.org/10.3847/0004-637X/823/1/6",
            "initial_age_yr": initial.age_yr, "initial_atmosphere_kg": atmosphere_mass,
            "initial_pressure_bar": cfg.atmosphere.surface_pressure_bar, "cases": histories,
            "limitations": ["Isotropic wind entrainment at the solid radius, circular-distance approximation and fixed surface gravity.",
                            "All MESA stellar mass loss treated as wind; no atmospheric replenishment.",
                            "Initial pressure at the first track age is an explicit screening interpretation, not canonical evolution.",
                            "Excludes XUV, photochemistry, magnetic shielding, ion escape and other loss mechanisms.",
                            "The capped inventory is a simplified screen, not a hydrodynamic simulation."]}
