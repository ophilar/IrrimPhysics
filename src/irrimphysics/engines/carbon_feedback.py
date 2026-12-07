"""Sequential, carbon-only climate/weathering/volcanism feedback."""
from __future__ import annotations

from dataclasses import asdict
from math import fsum, isclose, isfinite
from pathlib import Path

from irrimphysics.constants import YEAR_S
from irrimphysics.engines.carbonate import M_C, M_CO2
from irrimphysics.engines.climate_carbon import couple_epoch, candidate_vmr
from irrimphysics.engines.escape_dispatch import dispatch_epoch
from irrimphysics.physics.stellar import sample_stellar_state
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


def bounded_step(inventory, ocean, transfers, *, age, stop, max_step_yr,
                 max_mobile_change_fraction, min_step_yr):
    """Choose the largest safe explicit step from current rates, not a guessed grid."""
    if not all(isfinite(v) and v > 0 for v in (max_step_yr, min_step_yr, max_mobile_change_fraction)):
        raise ValueError("Invalid adaptive step controls")
    if min_step_yr > max_step_yr or max_mobile_change_fraction > 1 or stop <= age:
        raise ValueError("Invalid adaptive step interval")
    mobile = {"atmosphere", ocean}
    net = dict.fromkeys(inventory, 0.0)
    crossing = 0.0
    for t in transfers:
        rate = float(t["rate_kg_s"])
        origin, destination = t["from"], t["to"]
        if (not isfinite(rate) or rate < 0 or origin not in net or destination not in net
                or origin == destination or origin == "space" or t["element"] != "C"):
            raise ValueError("Invalid carbon transfer")
        net[origin] -= rate
        net[destination] += rate
        if (origin in mobile) != (destination in mobile):
            crossing += rate
    limit = min(max_step_yr, stop-age)
    if crossing > 0:
        limit = min(limit, max_mobile_change_fraction *
                    fsum(inventory[r]["C"] for r in mobile) / crossing / YEAR_S)
    for r, rate in net.items():
        if rate < 0:
            # Bound each reservoir's depletion as well as gross mobile exchange.
            limit = min(limit, max_mobile_change_fraction * inventory[r]["C"] / -rate / YEAR_S)
    if limit < min(min_step_yr, stop-age) or age+limit <= age:
        raise ValueError("No positive admissible step at the declared minimum resolution")
    end = min(stop, age+limit)
    # Rounding at Gyr ages can enlarge a small interval. Move one float
    # toward the current age if necessary.
    if end-age > limit:
        from math import nextafter
        end = nextafter(end, age)
    if end <= age or end-age < min(min_step_yr, stop-age):
        raise ValueError("Time step below declared or floating-point age resolution")
    return end


def carbon_escape(cfg, stellar, epoch, state, partition, snapshot, escape, *, output: Path):
    """Native escape only for a profile independently supplied at this exact age."""
    if escape["mode"] == "prescribed":
        rate = float(escape["carbon_kg_s"])
        if not isfinite(rate) or rate < 0 or not escape["source"].strip():
            raise ValueError("Require finite prescribed escape rate and source")
        return rate, {"mode": "prescribed", "source": escape["source"]}
    if escape["mode"] == "zephyrus":
        matching = [p for p in escape["profiles"] if float(p["age_yr"]) == epoch["age_yr"]]
        if len(matching) != 1:
            raise ValueError("Require exactly one qualified escape profile at the current step age")
        entry = matching[0]
        column = None
    elif escape["mode"] in ("zephyrus_agni", "zephyrus_photochem"):
        from irrimphysics.engines.agni_column import export_column

        native = Path(snapshot["native_output"]["path"])
        if file_provenance(native) != snapshot["native_output"]:
            raise ValueError("AGNI snapshot changed before escape coupling")
        column = export_column(native, output,
                               kzz_floor_m2_s=float(escape["kzz_floor_m2_s"]),
                               diffusion_source=escape["diffusion_source"])
        entry = {"path": column["escape_profile"]["path"],
                 "source": "Converged AGNI lower column; native ZEPHYRUS upper extension",
                 "equilibrium_temperature_k": escape["equilibrium_temperature_k"],
                 "opacity_m2_kg": escape["opacity_m2_kg"]}
    else:
        raise ValueError("Specify prescribed, zephyrus, zephyrus_agni or zephyrus_photochem")
    gas = partition["atmosphere"]
    evolved = cfg.model_copy(deep=True)
    evolved.atmosphere.surface_pressure_bar = gas["pressure_pa"]/1e5
    chemistry = None
    if escape["mode"] == "zephyrus_photochem":
        from irrimphysics.engines.photochem_epoch import run_column

        pc = escape["photochem"]
        # Spectrum selection must cover each adaptive epoch without a silent fallback.
        spectra = [s for s in pc["spectra"] if float(s["start_age_yr"]) <= epoch["age_yr"] < float(s["end_age_yr"])]
        if len(spectra) != 1:
            raise ValueError("Require exactly one explicit spectrum interval for the adaptive epoch")
        spectrum = spectra[0]
        chemistry = run_column(evolved, Path.cwd(), epoch=epoch,
                               settings=Path(pc["settings"]), mechanism=Path(pc["mechanism"]),
                               spectrum=Path(spectrum["path"]),
                               column=Path(column["photochem_column"]["path"]), radii=Path(pc["radii"]),
                               species=None, spectrum_source=spectrum["source"],
                               column_source="Current converged AGNI climate",
                               output=output / "photochem",
                               boundary_vmr=candidate_vmr(state, gas["co2_vmr"]),
                               escape_tolerances=pc["boundary_tolerances"])
        entry["path"] = chemistry["escape_profile"]["file"]["path"]
        entry["source"] = "Converged AGNI and Photochem column; native ZEPHYRUS upper extension"
    result = dispatch_epoch(evolved, stellar, age_yr=epoch["age_yr"],
        profile_path=Path(entry["path"]), xuv_path=Path(escape["xuv_path"]),
        settings_path=Path(escape["settings_path"]), profile_source=entry["source"],
        xuv_source=escape["xuv_source"], equilibrium_temperature_k=entry["equilibrium_temperature_k"],
        interior_flux_w_m2=state["internal_heat_flux_w_m2"], opacity_m2_kg=entry["opacity_m2_kg"],
        expected_boundary={"temperature_k": snapshot["native"]["temperature_k"],
            "vmr": candidate_vmr(state, gas["co2_vmr"]),
            "pressure_relative_tolerance": escape["boundary_pressure_relative_tolerance"],
            "temperature_tolerance_k": escape["boundary_temperature_tolerance_k"],
            "vmr_tolerance": escape["boundary_vmr_tolerance"]})
    unreviewed = set(result["flags"]) - set(escape["accepted_flags"])
    if unreviewed:
        raise ValueError(f"Unreviewed native escape flags: {sorted(unreviewed)}")
    if column is not None:
        result["agni_column"] = column
    if chemistry is not None:
        result["photochem_summary"] = file_provenance(output / "photochem/summary.json")
    return float(result["element_escape_kg_s"].get("C", 0.0)), result


def run_feedback(cfg, epochs: list[dict], plan: dict, *, stellar, root: Path, julia: Path,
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
        if "age_yr" in entry:
            if "epoch_index" in entry:
                raise ValueError("Use one epoch locator")
            epoch = {"kind": "explicit_age", **asdict(sample_stellar_state(stellar, float(entry["age_yr"])))}
        else:
            index = entry["epoch_index"]
            if type(index) is not int or not 0 <= index < len(epochs):
                raise ValueError("Invalid selected physical epoch index")
            epoch = {**epochs[index], **asdict(sample_stellar_state(stellar, float(epochs[index]["age_yr"])))}
        if selected and epoch["age_yr"] <= selected[-1]["age_yr"]:
            raise ValueError("Epoch ages must strictly increase")
        selected.append(epoch)
    if float(plan["initial_age_yr"]) != selected[0]["age_yr"]:
        raise ValueError("Initial inventory must correspond to the first selected stellar epoch")
    maximum = float(plan["max_step_yr"])
    minimum = float(plan["min_step_yr"])
    cap = plan["max_steps"]
    if (not isfinite(maximum) or not isfinite(minimum) or not 0 < minimum <= maximum
            or type(cap) is not int or cap < len(entries)):
        raise ValueError("Require positive adaptive step bounds and sufficient step budget")
    if plan["forcing_interpolation"] != "left_constant":
        raise ValueError("Declare piecewise-constant nonstellar forcing explicitly")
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
                              "Escape is prescribed or native ZEPHYRUS with supplied profiles or a freshly exported AGNI lower column; upper structure uses the native extension.",
                              "Ocean and atmospheric carbon are equilibrated before each transfer interval; oxygen and hydrogen balances are outside this model.",
                              "Require time-step refinement and native scientific qualification before promotion."]}
    write_json(output / "summary.json", report)
    i = 0
    epoch = selected[0]
    step = 0
    while True:
        if step >= cap:
            raise RuntimeError("Adaptive climate step budget exhausted")
        entry = entries[i]
        state = dict(entry["state"])
        if report["history"] and epoch["age_yr"] != selected[i]["age_yr"]:
            state["temperature_k"] = report["history"][-1]["surface_temperature_k"]
        if "mobile_carbon_kg" in state:
            raise ValueError("Mobile carbon must come from the ledger")
        state["mobile_carbon_kg"] = inventory["atmosphere"]["C"] + inventory[ocean]["C"]
        directory = output / f"step_{step:05d}"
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
        escape_rate, escape_result = carbon_escape(cfg, stellar, epoch, state, partition, snapshot, entry["escape"],
                                                    output=directory / "escape_column")
        transfers.append({"from": "atmosphere", "to": "space", "element": "C",
                          "rate_kg_s": escape_rate, "source": "Explicit escape model: " + entry["escape"]["mode"]})
        end = bounded_step(inventory, ocean, transfers, age=epoch["age_yr"], stop=selected[i+1]["age_yr"],
                           max_step_yr=maximum, min_step_yr=minimum,
                           max_mobile_change_fraction=plan["max_mobile_change_fraction"])
        final = advance_carbon(inventory, age=epoch["age_yr"], end=end,
                               ocean=ocean, transfers=transfers,
                               max_mobile_change_fraction=plan["max_mobile_change_fraction"])
        node["escape"] = escape_result
        node["weathering"] = weathering
        node["volcanism"] = volcanism
        if volcanism:
            node["volcanic_engine"] = native_provenance()
        node["transfer_step"] = final
        inventory = final["inventory_kg"]
        if not isclose(fsum(v["C"] for v in inventory.values()), total, rel_tol=1e-12, abs_tol=0):
            raise ArithmeticError("Feedback history carbon balance failed")
        write_json(output / "summary.json", report)
        step += 1
        if end == selected[i+1]["age_yr"]:
            i += 1
            epoch = selected[i]
        else:
            epoch = {"kind": "adaptive_age", **asdict(sample_stellar_state(stellar, end))}
    report["complete"] = True
    write_json(output / "summary.json", report)
    return report
