"""Time-resolved climate snapshots driven by the shared elemental ledger."""
from __future__ import annotations

from math import fsum, isclose, isfinite
from pathlib import Path

from irrimphysics.engines.climate_carbon import couple_epoch
from irrimphysics.engines.planetprofile_epoch import sample_history
from irrimphysics.io import write_json
from irrimphysics.provenance import file_provenance


def carbon_history(ledger: dict, ocean: str) -> tuple[list[float], dict[str, list[float]]]:
    """Validate carbon conservation, including space, before sampling stocks."""
    if ocean in ("atmosphere", "space"):
        raise ValueError("Require a distinct mixed-ocean reservoir")
    nodes = ledger["history"]
    total = float(ledger["initial_element_totals_kg"]["C"])
    if not isfinite(total) or total <= 0 or len(nodes) < 2:
        raise ValueError("Require a finite, positive carbon inventory history")
    names = set(nodes[0]["inventory_kg"])
    if not {"atmosphere", ocean, "space"}.issubset(names):
        raise ValueError("Require atmosphere, specified mixed-ocean and space reservoirs")
    ages = []
    stocks = {r: [] for r in sorted(names)}
    for node in nodes:
        age = float(node["age_yr"])
        if not isfinite(age) or age < 0 or (ages and age <= ages[-1]):
            raise ValueError("Ledger ages must strictly increase")
        inventory = node["inventory_kg"]
        if set(inventory) != names:
            raise ValueError("Reservoir set changed during history")
        values = {r: float(inventory[r]["C"]) for r in names}
        if any(not isfinite(v) or v < 0 for v in values.values()):
            raise ValueError("Invalid carbon reservoir inventory")
        if not isclose(fsum(values.values()), total, rel_tol=1e-12):
            raise ValueError("Carbon ledger does not conserve its initial inventory")
        if stocks["space"] and values["space"] < stocks["space"][-1]:
            raise ValueError("Escaped carbon cannot return from space")
        ages.append(age)
        for r, v in values.items():
            stocks[r].append(v)
    return ages, stocks


def prepare_epoch_states(epochs: list[dict], ledger: dict, plan: dict) -> list[dict]:
    """Derive the mobile carbon budget once, without overriding ledger authority."""
    ocean = plan["mixed_ocean_reservoir"]
    ages, stocks = carbon_history(ledger, ocean)
    cases = []
    for entry in plan["epochs"]:
        index = entry["epoch_index"]
        if type(index) is not int or not 0 <= index < len(epochs):
            raise ValueError("Invalid selected physical epoch index")
        epoch = epochs[index]
        age = float(epoch["age_yr"])
        if cases and age <= cases[-1]["epoch"]["age_yr"]:
            raise ValueError("Select unique, chronologically increasing physical epochs")
        state = dict(entry["state"])
        if "mobile_carbon_kg" in state:
            raise ValueError("Mobile carbon is derived from the ledger, not supplied twice")
        # Reservoir rates are constant within ledger intervals; linear stock
        # interpolation therefore follows the existing accounting model.
        atmosphere = sample_history(ages, stocks["atmosphere"], age)
        mixed_ocean = sample_history(ages, stocks[ocean], age)
        total = atmosphere + mixed_ocean
        if not isfinite(total) or total <= 0:
            raise ValueError("No positive mobile carbon budget at selected epoch")
        state["mobile_carbon_kg"] = total
        cases.append({"epoch_index": index, "epoch": epoch, "state": state,
                      "ledger_carbon_kg": {"atmosphere": atmosphere, ocean: mixed_ocean}})
    if not cases:
        raise ValueError("Require at least one physical epoch")
    return cases


def run_history(cfg, epochs: list[dict], ledger: dict, plan: dict, *, root: Path,
                julia: Path, output: Path, inputs: dict) -> dict:
    cases = prepare_epoch_states(epochs, ledger, plan)
    ocean = plan["mixed_ocean_reservoir"]
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"scenario": cfg.name, "inputs": inputs, "mixed_ocean_reservoir": ocean,
              "planned_epochs": len(cases), "completed_epochs": 0, "history": [],
              "complete": False,
              "limitations": [
                  "Prescribed ledger rates drive independent quasi-static climate–carbonate equilibria.",
                  "Only the combined carbon inventory is authoritative for each equilibrium.",
                  "Equilibrium redistribution is reported against the ledger, not silently written back.",
                  "Other elemental inventories, alkalinity, water phase and background gases require independent reconciliation.",
                  "No time-integrated temperature, autonomous feedback-driven rates or climate hysteresis solve.",
              ]}
    write_json(output / "summary.json", report)
    for case in cases:
        directory = output / f"epoch_{case['epoch_index']:03d}"
        result = couple_epoch(cfg, case["epoch"], case["state"], root=root, julia=julia,
                              output=directory, max_iterations=plan["max_iterations"],
                              relaxation=plan["relaxation"], tolerances=plan["tolerances"])
        if not result["converged"]:
            raise RuntimeError("Unconverged climate–carbon snapshot")
        final = result["history"][-1]
        carbonate = final["carbonate"]
        actual = {"atmosphere": carbonate["atmospheric_carbon_kg"], ocean: carbonate["ocean_carbon_kg"]}
        report["history"].append({
            "epoch_index": case["epoch_index"], "epoch": case["epoch"],
            "surface_temperature_k": final["native"]["temperature_k"],
            "atmosphere": carbonate["atmosphere"], "surface_ocean": carbonate["surface_ocean"],
            "carbon_equilibrium_kg": actual,
            "ledger_carbon_kg": case["ledger_carbon_kg"],
            "redistribution_relative_to_ledger_kg": {
                r: actual[r] - case["ledger_carbon_kg"][r] for r in actual},
            "carbon_closure_kg": carbonate["carbon_closure_kg"],
            "coupling_residuals": final["residuals"],
            "native_summary": file_provenance(directory / "summary.json"),
        })
        report["completed_epochs"] = len(report["history"])
        write_json(output / "summary.json", report)
    report["complete"] = True
    write_json(output / "summary.json", report)
    return report
