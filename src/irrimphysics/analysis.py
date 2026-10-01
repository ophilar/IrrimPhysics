from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Mapping


def boolean_intervals(
    rows: Iterable[Mapping],
    *,
    time_key: str,
    state_key: str,
    time_scale: float = 1.0,
) -> list[dict[str, float]]:
    rows = list(rows)
    intervals: list[dict[str, float]] = []
    start: float | None = None
    last: float | None = None

    for row in rows:
        t = float(row[time_key]) / time_scale
        state = bool(row[state_key])
        if state and start is None:
            start = t
        if not state and start is not None:
            intervals.append({"start": start, "end": last if last is not None else t})
            start = None
        last = t

    if start is not None and last is not None:
        intervals.append({"start": start, "end": last})
    return intervals


def climate_state(temperature_k: float) -> str:
    if temperature_k < 273.15:
        return "below_liquid_water_freezing_screen"
    if temperature_k > 373.15:
        return "above_liquid_water_boiling_screen"
    return "liquid_water_temperature_screen"


def analyze_climate_samples(results: list[dict]) -> dict:
    samples = sorted(results, key=lambda r: float(r["epoch"]["age_yr"]))
    classified = []
    for result in samples:
        temp = float(result["surface_temperature_k_final"])
        classified.append(
            {
                "age_gyr": float(result["epoch"]["age_yr"]) / 1e9,
                "irradiance_earth": float(result["epoch"]["irradiance_earth"]),
                "direction": result["epoch"].get("direction"),
                "target": result["epoch"].get("target"),
                "temperature_k": temp,
                "state": climate_state(temp),
                "balanced": bool(result.get("balanced", False)),
            }
        )

    brackets = []
    for a, b in zip(classified, classified[1:]):
        if a["state"] != b["state"]:
            brackets.append(
                {
                    "start_age_gyr": a["age_gyr"],
                    "end_age_gyr": b["age_gyr"],
                    "from_state": a["state"],
                    "to_state": b["state"],
                }
            )
    return {"samples": classified, "transition_brackets": brackets}


def write_climate_analysis(results: list[dict], path: str | Path) -> dict:
    analysis = analyze_climate_samples(results)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(analysis, indent=2), encoding="utf-8")
    return analysis
