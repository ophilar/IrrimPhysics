"""Native PROTEUS volatile partition history, with no inferred gross transfers."""
from __future__ import annotations

from math import fsum
from pathlib import Path
import tomllib

from irrimphysics.engines.proteus import read_helpfile
from irrimphysics.provenance import file_provenance

ELEMENTS = ("H", "O", "C", "N", "S")
PARTITIONS = {"atmosphere": "atm", "solid_mantle": "solid",
              "liquid_mantle": "liquid", "surface_condensates": "condensed"}


def inspect_partition_history(path: Path, config: Path) -> dict:
    settings = tomllib.loads(config.read_text(encoding="utf-8"))
    if settings["outgas"]["module"] != "calliope":
        raise ValueError("Require a CALLIOPE configuration for this diagnostic")
    oxygen_mode = settings.get("planet", {}).get("fO2_source", "unspecified in supplied config")
    fields = ("Time", "age_star", "esc_kg_cumulative", "M_desiccated",
              *(f"{e}_kg_{s}" for e in ELEMENTS
                for s in (*PARTITIONS.values(), "trapped", "total")))
    history = []
    peaks = dict.fromkeys(ELEMENTS, 0.0)
    for row in read_helpfile(path, fields):
        age, elapsed = row["age_star"], row["Time"]
        if (any(v < 0 for v in row.values())
                or (history and (elapsed < history[-1]["elapsed_yr"]
                                  or age < history[-1]["age_yr"]))):
            raise ValueError("Invalid volatile partition history")
        inventory = {r: {e: row[f"{e}_kg_{s}"] for e in ELEMENTS}
                     for r, s in PARTITIONS.items()}
        trapped = {e: row[f"{e}_kg_trapped"] for e in ELEMENTS}
        total = {e: row[f"{e}_kg_total"] for e in ELEMENTS}
        residual = {e: fsum(inventory[r][e] for r in inventory) - total[e] for e in ELEMENTS}
        for e in ELEMENTS:
            peaks[e] = max(peaks[e], abs(residual[e]))
        node = {"age_yr": age, "elapsed_yr": elapsed, "inventory_kg": inventory,
                "native_total_kg": total, "partition_residual_kg": residual,
                "trapped_subset_kg": trapped,
                "trapped_excess_over_solid_kg": {
                    e: max(0.0, trapped[e] - inventory["solid_mantle"][e]) for e in ELEMENTS},
                "native_bulk_escaped_kg": row["esc_kg_cumulative"],
                "native_bulk_desiccated_kg": row["M_desiccated"]}
        if history:
            prior = history[-1]
            node["net_inventory_change_kg"] = {
                r: {e: inventory[r][e] - prior["inventory_kg"][r][e] for e in ELEMENTS}
                for r in inventory}
            node["net_native_total_change_kg"] = {
                e: total[e] - prior["native_total_kg"][e] for e in ELEMENTS}
        history.append(node)
    if len(history) < 2 or history[-1]["elapsed_yr"] <= history[0]["elapsed_yr"]:
        raise ValueError("Native partition history did not advance")
    return {"inputs": {"helpfile": file_provenance(path), "configuration": file_provenance(config)},
            "oxygen_budget_mode": oxygen_mode, "elements": list(ELEMENTS),
            "peak_absolute_partition_residual_kg": peaks, "history": history,
            "limitations": [
                "Native volatile partitions only; not the total elemental mass of the rocky planet.",
                "Trapped mass is a subset of solid mantle and is not added to the inventory.",
                "Oxygen totals may be derived from redox chemistry rather than a closed oxygen budget.",
                "Bulk escaped and desiccated masses are not element-resolved fluxes.",
                "Stock differences are net changes, not gross volcanic or escape transfer rates.",
                "No automatic transfer to the closed reservoir ledger or scientific acceptance threshold.",
            ]}
