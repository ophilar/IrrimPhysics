from __future__ import annotations

from irrimphysics.config import ScenarioConfig
from irrimphysics.physics.planet import planet_metrics, rocky_radius_fractional_residual


def screening_metrics(cfg: ScenarioConfig) -> dict[str, float]:
    m = planet_metrics(cfg)
    return {
        "planet.gravity_earth": m.gravity_earth,
        "planet.gravity_m_s2": m.gravity_m_s2,
        "planet.mean_density_kg_m3": m.mean_density_kg_m3,
        "planet.escape_velocity_m_s": m.escape_velocity_m_s,
        "planet.water_depth_m": m.water_depth_m,
        "planet.basal_water_pressure_gpa": m.basal_water_pressure_pa / 1e9,
        "planet.rocky_radius_fractional_residual": rocky_radius_fractional_residual(
            cfg.planet.mass_earth, cfg.planet.radius_earth
        ),
    }
