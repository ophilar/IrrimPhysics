from __future__ import annotations

from dataclasses import dataclass

from irrimphysics.config import ScenarioConfig
from irrimphysics.constants import G, K_B, M_EARTH, R_EARTH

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
