"""Sequential multiphase equilibria and prescribed conservative transfers."""
from dataclasses import asdict
from math import fsum, isfinite
from pathlib import Path

from irrimphysics.engines.parcel_climate import couple_parcel
from irrimphysics.engines.parcel_restart import unchanged_parcel
from irrimphysics.engines.molecular_transfer import gas_transfers
from irrimphysics.constants import YEAR_S
from irrimphysics.io import write_json
from irrimphysics.physics.phase_transition import accept_equilibrium
from irrimphysics.physics.reservoirs import evolve_reservoirs
from irrimphysics.physics.stellar import sample_stellar_state
from irrimphysics.provenance import file_provenance


def evolve_parcels(cfg, stellar, plan, *, root: Path, julia: Path, executable: Path,
                   database: Path, output: Path, inputs: dict):
    entries = plan["epochs"]
    if len(entries) < 2:
        raise ValueError("Require at least two prescribed equilibrium ages")
    ages = [float(entry["age_yr"]) for entry in entries]
    maximum = float(plan["max_step_yr"])
    if (not isfinite(maximum) or maximum <= 0
            or any(not isfinite(a) or a < 0 for a in ages)
            or any(not 0 < b-a <= maximum for a,b in zip(ages,ages[1:]))):
        raise ValueError("Invalid epoch spacing or maximum interval")
    if float(plan["initial_age_yr"]) != ages[0]:
        raise ValueError("Initial inventory must match first epoch")
    # Resolve every stellar state before starting expensive native work.
    epochs = [{"kind":"parcel_evolution", **asdict(sample_stellar_state(stellar,a))} for a in ages]
    inventory = plan["initial_kg"]
    totals = {e:fsum(float(m[e]) for m in inventory.values()) for e in inventory["atmosphere"]}
    shared = plan["parcel"]
    participating = set(shared["reservoirs"].values())
    inventory = accept_equilibrium(inventory,inventory,totals,participating=participating)["inventory_kg"]
    if any("transfers" not in entry for entry in entries[:-1]) or any(k in entries[-1] for k in ("transfers", "gas_transfers")):
        raise ValueError("Each interval requires explicit transfers; final epoch has none")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"scenario":cfg.name,"inputs":inputs,"initial_element_totals_kg":totals,
              "initial_kg":inventory,"history":[],"complete":False,
              "limitations":["Quasi-static equilibria at prescribed ages with piecewise-constant supplied transfers.",
                             "Native checkpoints carry unchanged stocks or explicit molecular gas transfers; other changes require explicit chemical initialization.",
                             "Equilibrium redistributions must meet the existing ledger conservation tolerance.",
                             "No arbitrary chemical transfer reconstruction, autonomous flux generation or time-step error estimator."]}
    write_json(output/"summary.json",report)
    previous_checkpoint = None
    previous_inventory = None
    pending_gas = None
    state = None
    for i,(entry,epoch) in enumerate(zip(entries,epochs,strict=True)):
        age = epoch["age_yr"]
        local = {**shared,"age_yr":age,"climate":entry["climate"]}
        ledger = {"initial_element_totals_kg":totals,
                  "history":[{"age_yr":age,"inventory_kg":inventory}]}
        directory = output/f"epoch_{i:04d}"
        if "state" in entry:
            if pending_gas is not None:
                raise ValueError("Explicit new initialization conflicts with pending molecular updates")
            state = entry["state"]
            checkpoint = None
        else:
            if previous_checkpoint is None:
                raise ValueError("First epoch requires explicit native initialization")
            if pending_gas is None:
                unchanged_parcel(previous_inventory,inventory,participating)
                checkpoint = previous_checkpoint
            else:
                copies = pending_gas["copies"]
                masses = shared["element_molar_mass_kg_mol"]
                state = {**state, "expected_element_mol": {
                    e:fsum(inventory[r][e] for r in participating)/copies/masses[e]
                    for e in totals}}
                checkpoint = {**previous_checkpoint,"gas_updates":pending_gas["gas_mol"]}
                pending_gas = None
        coupled = couple_parcel(cfg,epoch,state,ledger,local,root=root,julia=julia,
                               executable=executable,database=database,output=directory,
                               checkpoint=checkpoint)
        if not coupled["converged"]:
            raise RuntimeError("Unconverged multiphase climate")
        candidate = coupled["qualification"]["candidate_inventory_kg"]
        accepted = accept_equilibrium(inventory,candidate,totals,participating=participating)
        inventory = accepted["inventory_kg"]
        previous_inventory = inventory
        previous_checkpoint = coupled["qualification"]["chemical_state"]["checkpoint"]
        node = {"age_yr":age,"epoch":epoch,**accepted,
                "native_summary":file_provenance(directory/"summary.json")}
        report["history"].append(node)
        write_json(output/"summary.json",report)
        if i < len(entries)-1:
            transfers = list(entry["transfers"])
            if entry.get("gas_transfers"):
                if any(t["from"] in participating or t["to"] in participating for t in transfers):
                    raise ValueError("Molecular continuation requires all participating transfers to be molecular")
                chemical = coupled["qualification"]["chemical_state"]
                copies = coupled["qualification"]["parcel_copies"]
                # Check the native molecular inventory before deriving any new rates.
                from irrimphysics.engines.parcel_gas import gas_mixture
                gas_mixture(chemical["gas_mol"],chemical["element_balance"],
                            relative=1e-12,absolute_mol=0)
                rates, amounts = gas_transfers(entry["gas_transfers"],chemical["gas_mol"],
                    participating=participating,inventory=inventory,
                    masses=shared["element_molar_mass_kg_mol"],copies=copies,
                    seconds=(ages[i+1]-age)*YEAR_S)
                transfers.extend(rates)
                pending_gas = {"copies":copies,"gas_mol":amounts}
                node["molecular_transfer"] = {"events":entry["gas_transfers"],**pending_gas}
            transfer = evolve_reservoirs({"initial_age_yr":age,"initial_kg":inventory,
                "intervals":[{"end_age_yr":ages[i+1],"transfers":transfers}]})["history"][-1]
            inventory = transfer["inventory_kg"]
            # Verify the original total rather than resetting the authority.
            accept_equilibrium(inventory,inventory,totals,participating=participating)
            node["transfer_step"] = transfer
            write_json(output/"summary.json",report)
    report["complete"] = True
    write_json(output/"summary.json",report)
    return report
