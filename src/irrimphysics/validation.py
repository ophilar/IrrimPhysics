from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import shutil

from irrimphysics.config import ScenarioConfig, resolve_repo_path
from irrimphysics.physics.moon import moon_stability_screen
from irrimphysics.physics.planet import planet_metrics, rocky_radius_fractional_residual


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    message: str


def validate_physics(cfg: ScenarioConfig) -> list[Check]:
    checks: list[Check] = []
    metrics = planet_metrics(cfg)

    checks.append(
        Check(
            "positive_gravity",
            "pass" if metrics.gravity_m_s2 > 0 else "fail",
            f"g={metrics.gravity_m_s2:.6g} m/s^2",
        )
    )
    checks.append(
        Check(
            "high_pressure_ice_screen",
            "warn" if metrics.high_pressure_ice_screen else "pass",
            f"basal pressure={metrics.basal_water_pressure_pa/1e9:.4g} GPa",
        )
    )

    residual = rocky_radius_fractional_residual(
        cfg.planet.mass_earth, cfg.planet.radius_earth
    )
    checks.append(
        Check(
            "rocky_mass_radius_screen",
            "pass" if abs(residual) <= 0.10 else "warn",
            f"fractional residual={residual:+.3f}; screening relation only",
        )
    )

    moon = moon_stability_screen(cfg)
    if moon.enabled:
        stable = bool(moon.outside_roche_screen and moon.inside_prograde_stability_screen)
        checks.append(
            Check(
                "moon_orbital_stability_screen",
                "pass" if stable else "fail",
                str(asdict(moon)),
            )
        )
    else:
        checks.append(Check("moon", "skip", "No moon candidate selected."))

    return checks


def validate_environment(
    cfg: ScenarioConfig, repo_root: str | Path | None = None
) -> list[Check]:
    root = Path(repo_root or Path.cwd())
    checks: list[Check] = []

    mesa = resolve_repo_path(cfg.star.mesa_track, root)
    checks.append(
        Check(
            "mesa_track",
            "pass" if mesa.exists() else "fail",
            str(mesa),
        )
    )

    for cmd in ["git", "python3", "vplanet"]:
        path = shutil.which(cmd)
        checks.append(Check(cmd, "pass" if path else "fail", path or "not found"))

    return checks


def failed(checks: list[Check]) -> bool:
    return any(c.status == "fail" for c in checks)
