"""Sequential, carbon-only climate/weathering/volcanism feedback."""
from __future__ import annotations

from math import fsum, isclose, isfinite
from pathlib import Path

from irrimphysics.constants import YEAR_S
from irrimphysics.engines.carbonate import M_C, M_CO2
from irrimphysics.engines.climate_carbon import couple_epoch
from irrimphysics.engines.volcanism import volcanic_transfers, native_provenance
from irrimphysics.engines.weathering import evaluate_weathering
from irrimphysics.io import write_json
from irrimphysics.physics.reservoirs import evolve_reservoirs
from irrimphysics.provenance import file_provenance


def equilibrate_carbon(inventory: dict, ocean: str, partition: dict) -> dict:
    """Project only carbon onto the equilibrated fluid partition."""
    if ocean in ("atmosphere", "space"):
        raise ValueError("Require a distinct mixed-ocean reservoir")
    if any(set(v) != {"C"} or not isfinite(v["C"]) or v["C"] < 0 for v in inventory.values()):
        raise ValueError("Feedback requires explicit carbon-only reservoir inventories")
    total = inventory["atmosphere"]["C"] + inventory[ocean]["C"]
    atmosphere = float(partition["atmospheric_carbon_kg"])
    dissolved = float(partition["ocean_carbon_kg"])
    if (not isfinite(total) or total <= 0 or not isfinite(atmosphere) or not isfinite(dissolved)
            or atmosphere < 0 or dissolved < 0 or atmosphere > total
            or not isclose(atmosphere + dissolved, total, rel_tol=1e-8, abs_tol=0)):
        raise ValueError("Carbon equilibrium inconsistent with ledger inventory")
    # Use the existing total as authority. This removes only the finite
    # root-solver closure error, rather than introducing a mass source.
    return {**inventory, "atmosphere": {"C": atmosphere}, ocean: {"C": total - atmosphere}}


def advance_carbon(inventory: dict, *, age: float, end: float, ocean: str,
                   transfers: list[dict], max_mobile_change_fraction: float) -> dict:
    """Advance with the shared ledger and reject an excessively coarse step."""
    if not 0 < max_mobile_change_fraction <= 1:
        raise ValueError("Require an explicit fractional mobile-carbon step bound")
    result = evolve_reservoirs({"initial_age_yr": age, "initial_kg": inventory,
                                "intervals": [{"end_age_yr": end, "transfers": transfers}]})
    final = result["history"][-1]
    mobile = {"atmosphere", ocean}
    initial = fsum(inventory[r]["C"] for r in mobile)
    crossing = fsum(t["transferred_kg"] for t in final["transfers"]
                    if (t["from"] in mobile) != (t["to"] in mobile))
    if initial <= 0 or crossing > initial * max_mobile_change_fraction:
        raise ValueError("Carbon exchange exceeds declared step bound; refine epoch spacing")
    return final


def run_feedback(cfg, epochs: list[dict], plan: dict, *, root: Path, julia: Path,
                 pacman: Path, output: Path, inputs: dict) -> dict:
    ocean = plan["mixed_ocean_reservoir"]
    inventory = plan["initial_kg"]
    if ocean in ("atmosphere", "space") or not {"atmosphere", ocean, "space"}.issubset(inventory):
        raise ValueError("Require atmosphere, mixed ocean and space inventories")
    if any(set(v) != {"C"} or not isfinite(v["C"]) or v["C"] < 0 for v in inventory.values()):
        raise ValueError("Feedback requires explicit carbon-only reservoir inventories")
    total = fsum(v["C"] for v in inventory.values())
    entries = plan["epochs"]
    if len(entries) < 2:
        raise ValueError("Require at least two selected epochs")
    selected = []
    for entry in entries:
        index = entry["epoch_index"]
        if type(index) is not int or not 0 <= index < len(epochs):
            raise ValueError("Invalid selected physical epoch index")
        epoch = epochs[index]
        if selected and epoch["age_yr"] <= selected[-1]["age_yr"]:
            raise ValueError("Epoch ages must strictly increase")
        selected.append(epoch)
    if float(plan["initial_age_yr"]) != selected[0]["age_yr"]:
        raise ValueError("Initial inventory must correspond to the first selected stellar epoch")
    maximum = float(plan["max_step_yr"])
    if (not isfinite(maximum) or maximum <= 0
            or any(b["age_yr"]-a["age_yr"] > maximum for a,b in zip(selected,selected[1:]))):
        raise ValueError("Selected epoch spacing exceeds declared time step")
    if not 0 < float(plan["max_mobile_change_fraction"]) <= 1:
        raise ValueError("Invalid mobile carbon exchange limit")
    feed_tolerance = float(plan["volcanic_feed_relative_tolerance"])
    if not isfinite(feed_tolerance) or feed_tolerance < 0:
        raise ValueError("Require finite nonnegative volcanic feed tolerance")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"scenario": cfg.name, "inputs": inputs, "initial_element_totals_kg": {"C": total},
              "mixed_ocean_reservoir": ocean, "history": [], "complete": False,
              "limitations": ["Carbon-only quasi-static explicit feedback with piecewise-constant rates.",
                              "Water, oxygen, nitrogen, alkalinity, tectonics and magma production are prescribed.",
                              "Volcanic carbon delivered to the fluid reservoir is conditional on supplied transport and oxidation assumptions.",
                              "Escape is a prescribed carbon transfer, not a coupled thermosphere solve.",
                              "Ocean and atmospheric carbon are equilibrated before each transfer interval; oxygen and hydrogen balances are outside this model.",
                              "Require time-step refinement and native scientific qualification before promotion."]}
    write_json(output / "summary.json", report)
    for i, (entry, epoch) in enumerate(zip(entries, selected, strict=True)):
        state = dict(entry["state"])
        if "mobile_carbon_kg" in state:
            raise ValueError("Mobile carbon must come from the ledger")
        state["mobile_carbon_kg"] = inventory["atmosphere"]["C"] + inventory[ocean]["C"]
        directory = output / f"epoch_{entry['epoch_index']:03d}"
        result = couple_epoch(cfg, epoch, state, root=root, julia=julia, output=directory,
                              max_iterations=plan["max_iterations"], relaxation=plan["relaxation"],
                              tolerances=plan["tolerances"])
        if not result["converged"]:
            raise RuntimeError("Unconverged climate–carbon state")
        snapshot = result["history"][-1]
        partition = snapshot["carbonate_at_native_temperature"]
        previous = inventory
        inventory = equilibrate_carbon(inventory, ocean, partition)
        node = {"epoch": epoch, "inventory_kg": inventory,
                "equilibrium_redistribution_kg": {r: inventory[r]["C"] - previous[r]["C"]
                                                  for r in ("atmosphere", ocean)},
                "carbon_closure_kg": fsum(v["C"] for v in inventory.values()) - total,
                "climate_summary": file_provenance(directory / "summary.json"),
                "surface_temperature_k": snapshot["native"]["temperature_k"],
                "atmosphere": partition["atmosphere"], "surface_ocean": partition["surface_ocean"]}
        report["history"].append(node)
        write_json(output / "summary.json", report)
        if i == len(entries)-1:
            break
        # PACMAN's fluid inventory is in CO2-equivalent kg, not elemental C.
        gas, water = partition["atmosphere"], partition["surface_ocean"]
        weather = dict(entry["weathering"])
        derived = {"age_yr": epoch["age_yr"],
                   "co2_partial_pressure_pa": gas["co2_partial_pressure_pa"],
                   "surface_temperature_k": snapshot["native"]["temperature_k"],
                   "fluid_co2_kg": state["mobile_carbon_kg"] * M_CO2/M_C,
                   "ocean_ph": water["pH_total"],
                   "ocean_saturation": water["saturation_calcite"],
                   "mean_molar_mass_kg_mol": gas["mean_molar_mass_kg_mol"]}
        if set(derived) & set(weather):
            raise ValueError("Do not override converged weathering state")
        weathering = evaluate_weathering(cfg, {**weather, **derived}, pacman)
        if entry["weathering_destination"] in ("atmosphere", ocean, "space"):
            raise ValueError("Weathering destination must be a solid carbon reservoir")
        transfers = []
        volcanism = []
        volcanic_rate = 0.0
        for event in entry["volcanism"]:
            if ("pressure_bar" in event or event["to"] not in ("atmosphere", ocean)
                    or event["from"] in ("atmosphere", ocean, "space")):
                raise ValueError("Volcanic pressure is derived; destination must be mobile")
            overburden = float(event["overburden_pressure_pa"])
            delivery = float(event["carbon_delivery_fraction"])
            if not isfinite(overburden) or overburden < 0 or not 0 <= delivery <= 1:
                raise ValueError("Require physical overburden and explicit carbon delivery fraction")
            if overburden > 0 and event["to"] == "atmosphere":
                raise ValueError("Submarine volcanic carbon must enter the specified ocean reservoir")
            if not event["delivery_source"].strip():
                raise ValueError("Carbon delivery requires an explicit source")
            native = volcanic_transfers({**event, "pressure_bar": (gas["pressure_pa"]+overburden)/1e5})
            feed = native["feed_element_kg_s"]["C"]
            if native["feed_excess_kg_s"]["C"] > feed * feed_tolerance:
                raise ValueError("Volcanic carbon output exceeds the supplied magma feed")
            rate = native["element_kg_s"]["C"] * delivery
            volcanic_rate += rate
            transfers.append({"from": event["from"], "to": event["to"], "element": "C",
                              "rate_kg_s": rate, "source": "VolcGases and " + event["delivery_source"]})
            volcanism.append({"native": native, "delivered_carbon_kg_s": rate})
        rate = weathering["potential_carbon_transfer_kg_s"]
        # Reuse the native PACMAN low-CO2 limiter (Main_code_callable.py).
        if 0 < gas["co2_partial_pressure_pa"] < 50:
            rate = min(rate, volcanic_rate)
        transfers.append({"from": ocean, "to": entry["weathering_destination"], "element": "C",
                          "rate_kg_s": rate, "source": "PACMAN weathering: " + weather["source"]})
        escape = entry["escape"]
        transfers.append({"from": "atmosphere", "to": "space", "element": "C",
                          "rate_kg_s": float(escape["carbon_kg_s"]), "source": escape["source"]})
        final = advance_carbon(inventory, age=epoch["age_yr"], end=selected[i+1]["age_yr"],
                               ocean=ocean, transfers=transfers,
                               max_mobile_change_fraction=plan["max_mobile_change_fraction"])
        node["weathering"] = weathering
        node["volcanism"] = volcanism
        if volcanism:
            node["volcanic_engine"] = native_provenance()
        node["transfer_step"] = final
        inventory = final["inventory_kg"]
        if not isclose(fsum(v["C"] for v in inventory.values()), total, rel_tol=1e-12, abs_tol=0):
            raise ArithmeticError("Feedback history carbon balance failed")
        write_json(output / "summary.json", report)
    report["complete"] = True
    write_json(output / "summary.json", report)
    return report
