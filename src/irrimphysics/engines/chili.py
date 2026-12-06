"""Compare CHILI-standard scalar histories without extrapolation."""
from __future__ import annotations

from bisect import bisect_left
import csv
from math import isfinite
from pathlib import Path

from irrimphysics.provenance import file_provenance

FIELDS = ("T_surf(K)", "T_pot(K)", "phi(vol_frac)", "p_surf(bar)")
MODELS = ("gooey", "lincs", "moai", "neongooey", "pacman", "planatmo")


def read_history(path: Path) -> tuple[list[float], list[dict[str, float]]]:
    times = []
    states = []
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not {"t(yr)", *FIELDS}.issubset(reader.fieldnames):
            raise ValueError(f"Missing CHILI columns: {path}")
        for row in reader:
            t = float(row["t(yr)"])
            state = {key: float(row[key]) for key in FIELDS}
            if not isfinite(t) or t < 0 or not all(isfinite(v) for v in state.values()):
                raise ValueError(f"Invalid CHILI history: {path}")
            if times and t < times[-1]:
                raise ValueError(f"Nonmonotonic CHILI history: {path}")
            if times and t == times[-1]:
                states[-1] = state  # last recorded state at duplicate times
            else:
                times.append(t)
                states.append(state)
    if len(times) < 2:
        raise ValueError(f"Insufficient CHILI history: {path}")
    return times, states


def sample_history(history: tuple[list[float], list[dict[str, float]]], t: float) -> dict | None:
    times, states = history
    if t < times[0] or t > times[-1]:
        return None
    i = bisect_left(times, t)
    if times[i] == t:
        return states[i]
    w = (t - times[i - 1]) / (times[i] - times[i - 1])
    return {key: states[i - 1][key] + w * (states[i][key] - states[i - 1][key]) for key in FIELDS}


def compare_earth(candidate: Path, chili_checkout: Path, ages_yr: list[float]) -> dict:
    if not ages_yr or any(not isfinite(t) or t < 0 for t in ages_yr):
        raise ValueError("Supply finite nonnegative comparison ages")
    candidate_history = read_history(candidate)
    root = chili_checkout / "intercomparison" / "outputs"
    reference_paths = {name: root / name / f"evolution-{name}-earth-data.csv" for name in MODELS}
    references = {name: read_history(path) for name, path in reference_paths.items()}
    samples = []
    for t in sorted(set(ages_yr)):
        current = sample_history(candidate_history, t)
        available = {name: state for name, history in references.items() if (state := sample_history(history, t)) is not None}
        comparisons = {}
        if current is not None and available:
            for key in FIELDS:
                lo = min(s[key] for s in available.values())
                hi = max(s[key] for s in available.values())
                comparisons[key] = {"candidate": current[key], "min": lo, "max": hi,
                                    "within_envelope": lo <= current[key] <= hi}
        samples.append({"age_yr": t, "candidate": current, "reference_models": list(available),
                        "comparisons": comparisons})
    return {"case": "CHILI Earth", "samples": samples,
            "input_provenance": {"candidate": file_provenance(candidate),
                                 "references": {name: file_provenance(path) for name, path in reference_paths.items()}},
            "limitations": ["Linear time interpolation; last row at equal times; no extrapolation.",
                            "Intermodel spread is descriptive, not a scientific acceptance tolerance.",
                            "Melt fraction is by volume, not by mass."]}
