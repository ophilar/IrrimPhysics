from __future__ import annotations

import csv
from bisect import bisect_left
from math import isclose, isfinite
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


def validated_stellar_states(states: list[StellarState]) -> tuple[list[StellarState], float]:
    """Validate the shared adiabatic history and retain the last duplicate age."""
    if not states:
        raise ValueError("Require a stellar history")
    orbit_constant = states[0].mass_solar * states[0].semimajor_axis_au
    unique = {}
    previous = -1.0
    for state in states:
        if (not isfinite(state.age_yr) or state.age_yr < previous or state.age_yr < 0
                or any(not isfinite(x) or x <= 0 for x in
                       (state.mass_solar, state.radius_solar, state.semimajor_axis_au))
                or not isfinite(state.luminosity_solar) or state.luminosity_solar <= 0
                or not isclose(state.mass_solar * state.semimajor_axis_au, orbit_constant, rel_tol=1e-10)):
            raise ValueError("Invalid adiabatic stellar history")
        unique[state.age_yr] = state
        previous = state.age_yr
    return list(unique.values()), orbit_constant


def sample_stellar_state(states: list[StellarState], age_yr: float) -> StellarState:
    """Interpolate native mass, radius and luminosity, then derive orbit and flux."""
    states, orbit_constant = validated_stellar_states(states)
    unique = {s.age_yr: s for s in states}
    ages = list(unique)
    if not isfinite(age_yr) or not ages[0] <= age_yr <= ages[-1]:
        raise ValueError("Epoch outside native stellar history")
    i = bisect_left(ages, age_yr)
    if ages[i] == age_yr:
        a = b = unique[age_yr]
        weight = 0.0
    else:
        a, b = unique[ages[i-1]], unique[ages[i]]
        weight = (age_yr-a.age_yr)/(b.age_yr-a.age_yr)
    mass, radius, luminosity = (getattr(a, key) + weight*(getattr(b,key)-getattr(a,key))
                                for key in ("mass_solar", "radius_solar", "luminosity_solar"))
    orbit = orbit_constant / mass
    return StellarState(age_yr, mass, radius, luminosity,
                        T_SUN * (luminosity/radius**2)**0.25, orbit, luminosity/orbit**2)
