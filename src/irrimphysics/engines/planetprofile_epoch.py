"""Physical boundary targets for quasi-static PlanetProfile candidates."""
from __future__ import annotations

from bisect import bisect_left
from math import isfinite
from typing import Sequence


def sample_history(ages: Sequence[float], values: Sequence[float], age_yr: float) -> float:
    """Interpolate within a native history; reject extrapolation or invalid data."""
    if (len(ages) != len(values) or not len(ages)
            or not isfinite(age_yr) or age_yr < 0
            or any(not isfinite(a) or a < 0 for a in ages)
            or any(not isfinite(v) for v in values)
            or any(b <= a for a, b in zip(ages, ages[1:]))):
        raise ValueError("Invalid thermal history or epoch")
    if not ages[0] <= age_yr <= ages[-1]:
        raise ValueError("Epoch outside native thermal history")
    i = bisect_left(ages, age_yr)
    if ages[i] == age_yr:
        return float(values[i])
    w = (age_yr - ages[i - 1]) / (ages[i] - ages[i - 1])
    return float(values[i - 1] + w * (values[i] - values[i - 1]))


def compare_targets(targets: dict[str, float], profile: dict[str, float]) -> dict:
    """Return signed physical residuals, without inventing acceptance tolerances."""
    residuals = {}
    for key, target in targets.items():
        # Mtot_kg is the model's calculated mass, not the supplied mass.
        actual = profile["Mtot_kg" if key == "M_kg" else key]
        if not isfinite(target) or not isfinite(actual):
            raise ValueError(f"Nonfinite profile comparison: {key}")
        residuals[key] = {"target": target, "model": actual,
                          "residual": actual - target,
                          "relative_residual": (actual - target) / target if target else None}
    return residuals
