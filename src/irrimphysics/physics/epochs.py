from __future__ import annotations

from dataclasses import asdict

from irrimphysics.physics.stellar import StellarState


def interpolate_flux_crossing(
    a: StellarState, b: StellarState, target: float
) -> dict[str, float] | None:
    fa, fb = a.irradiance_earth, b.irradiance_earth
    if fa == fb or (target - fa) * (target - fb) > 0:
        return None
    t = (target - fa) / (fb - fa)
    return {
        "age_yr": a.age_yr + t * (b.age_yr - a.age_yr),
        "irradiance_earth": target,
        "luminosity_solar": a.luminosity_solar + t * (b.luminosity_solar - a.luminosity_solar),
        "radius_solar": a.radius_solar + t * (b.radius_solar - a.radius_solar),
        "mass_solar": a.mass_solar + t * (b.mass_solar - a.mass_solar),
        "effective_temperature_k": a.effective_temperature_k + t * (
            b.effective_temperature_k - a.effective_temperature_k
        ),
        "semimajor_axis_au": a.semimajor_axis_au + t * (
            b.semimajor_axis_au - a.semimajor_axis_au
        ),
    }


def select_physical_epochs(
    states: list[StellarState], flux_targets: list[float]
) -> list[dict[str, float | str]]:
    epochs: list[dict[str, float | str]] = []
    for target in flux_targets:
        for a, b in zip(states, states[1:]):
            hit = interpolate_flux_crossing(a, b, target)
            if hit is not None and b.irradiance_earth >= a.irradiance_earth:
                epochs.append({"kind": "rising_flux_crossing", "target": target, **hit})
                break

    max_flux = max(states, key=lambda s: s.irradiance_earth)
    max_radius = max(states, key=lambda s: s.radius_solar)
    final = states[-1]
    for kind, state in [
        ("peak_irradiance", max_flux),
        ("maximum_stellar_radius", max_radius),
        ("final_track_state", final),
    ]:
        epochs.append({"kind": kind, **asdict(state)})
    return epochs
