"""Apply qualified native elemental escape snapshots to the shared reservoir ledger."""
from __future__ import annotations

from copy import deepcopy
import json
from math import isfinite
from pathlib import Path

from irrimphysics.engines.escape_dispatch import check_elemental_rates
from irrimphysics.provenance import file_provenance


def escape_transfers(snapshot: dict, *, age_yr: float, elements: set[str],
                     accepted_flags: dict, source: str) -> list[dict]:
    """Convert all native elemental rates; never silently drop untracked loss."""
    if (not isfinite(age_yr) or age_yr < 0 or snapshot["age_yr"] != age_yr
            or not isinstance(source, str) or not source.strip()
            or not snapshot["engine_version"]):
        raise ValueError("Require a native escape snapshot at the interval start and its source")
    flags = snapshot["flags"]
    if not isinstance(flags, dict) or flags != accepted_flags:
        raise ValueError("Native escape flags differ from explicitly reviewed flags")
    rates = {e: float(v) for e, v in snapshot["element_escape_kg_s"].items()}
    check_elemental_rates(float(snapshot["total_escape_kg_s"]), rates)
    missing = {e for e, v in rates.items() if v > 0 and e not in elements}
    if missing:
        raise ValueError(f"Nonzero escape for untracked elements: {sorted(missing)}")
    return [{"from": "atmosphere", "to": "space", "element": e,
             "rate_kg_s": v, "source": source}
            for e,v in sorted(rates.items()) if v > 0]


def expand_escape(problem: dict, *, base: Path) -> tuple[dict, list[dict]]:
    """Expand one explicitly referenced native snapshot per ledger interval."""
    expanded = deepcopy(problem)
    elements = set(expanded["initial_kg"]["atmosphere"])
    age = float(expanded["initial_age_yr"])
    diagnostics = []
    for interval in expanded["intervals"]:
        spec = interval.pop("native_escape", None)
        if spec is not None:
            path = base / spec["snapshot"]
            evidence = file_provenance(path)
            snapshot = json.loads(path.read_text(encoding="utf-8"))
            if file_provenance(path) != evidence:
                raise ValueError("Escape snapshot changed during read")
            if any(t["from"] == "atmosphere" and t["to"] == "space"
                   for t in interval["transfers"]):
                raise ValueError("Native escape and manual atmospheric escape cannot share an interval")
            transfers = escape_transfers(snapshot, age_yr=age, elements=elements,
                                          accepted_flags=spec["accepted_flags"],
                                          source="ZEPHYRUS snapshot: " + evidence["sha256"])
            interval["transfers"].extend(transfers)
            diagnostics.append({"age_yr": age, "end_age_yr": interval["end_age_yr"],
                                "input": evidence, "engine_version": snapshot["engine_version"],
                                "native_flags": snapshot["flags"],
                                "total_escape_kg_s": snapshot["total_escape_kg_s"],
                                "element_escape_kg_s": snapshot["element_escape_kg_s"]})
        age = float(interval["end_age_yr"])
    return expanded, diagnostics
