from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from irrimphysics.config import ScenarioConfig, resolve_repo_path
from irrimphysics.constants import T_SUN


@dataclass(frozen=True)
class StellarState:
    age_yr: float
    mass_solar: float
    radius_solar: float
    luminosity_solar: float
    effective_temperature_k: float
    semimajor_axis_au: float
    irradiance_earth: float


def load_mesa_history(
    cfg: ScenarioConfig, repo_root: str | Path | None = None
) -> list[StellarState]:
    track = resolve_repo_path(cfg.star.mesa_track, repo_root)
    raw: list[dict[str, float]] = []
    with track.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            age = float(row["age"])
            if age < cfg.star.minimum_track_age_years:
                continue
            raw.append(
                {
                    "age": age,
                    "mass": float(row["mass"]),
                    "radius": float(row["radius"]),
                    "luminosity": float(row["luminosity"]),
                }
            )
    if not raw:
        raise RuntimeError(f"No usable MESA rows in {track}")

    m0 = raw[0]["mass"]
    if abs(m0 - cfg.star.initial_mass_solar) > 0.01:
        raise ValueError(
            "Selected stellar track does not match star.initial_mass_solar: "
            f"track starts at {m0:.6g} M_sun, scenario requests "
            f"{cfg.star.initial_mass_solar:.6g} M_sun"
        )

    result: list[StellarState] = []
    for row in raw:
        # Slow isotropic mass loss: a M_star = constant.
        a = cfg.planet.initial_semimajor_axis_au * m0 / row["mass"]
        flux = row["luminosity"] / (a * a)
        teff = T_SUN * (row["luminosity"] / row["radius"] ** 2) ** 0.25
        result.append(
            StellarState(
                age_yr=row["age"],
                mass_solar=row["mass"],
                radius_solar=row["radius"],
                luminosity_solar=row["luminosity"],
                effective_temperature_k=teff,
                semimajor_axis_au=a,
                irradiance_earth=flux,
            )
        )
    return result
