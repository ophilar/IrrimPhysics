"""Closed finite gas–aqueous–mineral parcel using native PHREEQC."""
from __future__ import annotations

from math import fsum, isfinite, isclose
from fractions import Fraction
from irrimphysics.physics.reservoirs import inventory_residual
from pathlib import Path
import re

from irrimphysics.engines.phreeqc import run_reaction
from irrimphysics.engines.parcel_restart import load_checkpoint, restart_text
from irrimphysics.io import write_json
from irrimphysics.provenance import file_provenance

PHASES = ("aqueous", "gas", "solid", "other")


def phase_balance(values: dict, expected: dict, *, relative: float, absolute_mol: float) -> dict:
    if (not expected or any(not isfinite(v) or v < 0 for v in expected.values())
            or not isfinite(relative) or not 0 < relative < 1
            or not isfinite(absolute_mol) or absolute_mol < 0):
        raise ValueError("Invalid independent elemental budget or tolerance")
    report = {}
    for e, target in expected.items():
        phases = {p: float(values[f"{e}_{p}"]) for p in PHASES}
        total = float(values[f"{e}_total"])
        if any(not isfinite(v) or v < 0 for v in (*phases.values(), total)):
            raise ValueError(f"Invalid phase inventory: {e}")
        tol=max(Fraction(absolute_mol),Fraction(relative)*Fraction(target))
        if phases["other"]>0:
            raise ValueError(f"Unexpected additional phase for {e}")
        partition=inventory_residual(phases.values(),(total,))
        residual=inventory_residual((total,),(target,))
        if abs(partition)>tol or abs(residual)>tol:
            raise ValueError(f"Elemental inventory does not close: {e}")
        report[e]={"phase_mol":phases,"total_mol":total,
                   "expected_mol":target,"residual_mol":float(residual),
                   "partition_residual_mol":float(partition)}
    return report


def build_case(state: dict, *, target_pressure_atm: float | None = None,
               target_temperature_k: float | None = None,
               raw_state: str | None = None, gas_updates: dict | None = None) -> tuple[str, list[str]]:
    """Construct one batch reaction, with no open gas or mineral boundary."""
    def number(name, *, positive=False):
        x = float(state[name])
        if not isfinite(x) or (positive and x <= 0):
            raise ValueError(f"Invalid {name}")
        return x

    def quantities(name, pattern):
        values = {k: float(v) for k,v in state[name].items()}
        if any(not re.fullmatch(pattern,k) or not isfinite(v) or v < 0 for k,v in values.items()):
            raise ValueError(f"Invalid {name}")
        return values

    water = number("water_kg", positive=True)
    temp = number("temperature_c")
    pressure = number("aqueous_pressure_atm", positive=True)
    volume = number("headspace_l", positive=True)
    ph, pe = number("initial_ph"), number("initial_pe")
    if temp <= -273.15 or not state["source"].strip():
        raise ValueError("Require physical parcel temperature and source")
    aqueous = quantities("aqueous_mol_per_kg_water", r"[A-Z][a-z]?(?:\([+-]?\d+\))?")
    gas = quantities("initial_gas_partial_pressure_atm", r"[A-Za-z0-9_+.-]+\(g\)")
    solid = quantities("initial_mineral_mol", r"[A-Za-z0-9_+.-]+")
    expected = quantities("expected_element_mol", r"[A-Z][a-z]?")
    if (not gas or fsum(gas.values()) <= 0 or not solid or not {"H","O","C"}.issubset(expected)
            or not all(v > 0 for v in (expected["H"], expected["O"], expected["C"]))):
        raise ValueError("Require finite headspace, mineral assemblage and explicit H/O/C budget")
    if any(k in ("H", "O") or k.startswith(("H(", "O(")) for k in aqueous):
        raise ValueError("Water and initial pH/pe specify the aqueous H/O basis")
    if any(k.split("(")[0] not in expected for k in aqueous):
        raise ValueError("Every supplied aqueous element needs an independent budget")
    # The user supplies expected total moles independently, including the
    # initialized gas EOS and aqueous water/acid-base inventory.
    lines = ["SOLUTION 1", f"    temp {temp:.17g}", f"    pressure {pressure:.17g}",
             f"    pH {ph:.17g}", f"    pe {pe:.17g}", "    units mol/kgw",
             f"    -water {water:.17g}"]
    lines.extend(f"    {k} {v:.17g}" for k,v in aqueous.items())
    lines.append("GAS_PHASE 1")
    if target_pressure_atm is None:
        lines.append("    -fixed_volume")
    else:
        if not isfinite(target_pressure_atm) or target_pressure_atm <= 0:
            raise ValueError("Require positive finite target pressure")
        lines.extend(["    -fixed_pressure", f"    -pressure {target_pressure_atm:.17g}"])
    lines.extend([f"    -volume {volume:.17g}", f"    -temperature {temp:.17g}"])
    lines.extend(f"    {k} {v:.17g}" for k,v in gas.items())
    lines.append("EQUILIBRIUM_PHASES 1")
    lines.extend(f"    {k} 0 {v:.17g}" for k,v in solid.items())
    if raw_state is not None:
        if target_pressure_atm is None:
            raise ValueError("Native restart requires a fixed-pressure target")
        lines = [restart_text(raw_state).rstrip(), "GAS_PHASE_MODIFY 1",
                 "    -type 0", f"    -total_p {target_pressure_atm:.17g}"]
        if gas_updates is not None:
            if (set(gas_updates) != set(gas)
                    or any(not isfinite(v) or v < 0 for v in gas_updates.values())
                    or fsum(gas_updates.values()) <= 0):
                raise ValueError("Invalid complete native gas update")
            lines.append(f"    -total_moles {fsum(gas_updates.values()):.17g}")
            for name, amount in sorted(gas_updates.items()):
                lines.extend([f"    -component {name}", f"        -moles {amount:.17g}",
                              f"        -initial_moles {amount:.17g}"])
        lines.extend(["USE solution 1", "USE gas_phase 1", "USE equilibrium_phases 1"])
    elif gas_updates is not None:
        raise ValueError("Molecular updates require a native checkpoint")
    if target_pressure_atm is not None:
        # Change the aqueous pressure in the reaction, not the initial solution.
        lines.extend(["REACTION_PRESSURE 1", f"    {target_pressure_atm:.17g}"])
    if target_temperature_k is not None:
        if not isfinite(target_temperature_k) or target_temperature_k <= 0:
            raise ValueError("Require positive finite reaction temperature")
        lines.extend(["REACTION_TEMPERATURE 1", f"    {target_temperature_k-273.15:.17g}"])
    columns = ["gas_pressure_atm", "water_kg", "ph_final", "temperature_k"]
    basic = ['PUNCH GAS_P, TOT("water"), -LA("H+"), TK']
    for i, name in enumerate(sorted(gas)):
        columns.append(f"gas_mol_{i}")
        basic.append(f'PUNCH GAS("{name}")')
    for e in sorted(expected):
        columns.extend([f"{e}_total", *(f"{e}_{p}" for p in PHASES)])
        basic.extend([
            f'zsum = SYS("{e}", zcount, zname$, ztype$, zamount)',
            "zaq = 0 : zg = 0 : zs = 0 : zo = 0",
            "FOR zi = 1 TO zcount",
            'IF ztype$(zi) = "aq" THEN zaq = zaq + zamount(zi)',
            'IF ztype$(zi) = "gas" THEN zg = zg + zamount(zi)',
            'IF ztype$(zi) = "equi" THEN zs = zs + zamount(zi)',
            'IF ztype$(zi) <> "aq" AND ztype$(zi) <> "gas" AND ztype$(zi) <> "equi" THEN zo = zo + zamount(zi)',
            "NEXT zi",
            "PUNCH zsum, zaq, zg, zs, zo",
        ])
    lines.extend(["SELECTED_OUTPUT 1", "    -file phases.sel", "    -reset false",
                  "    -simulation true", "    -state true", "    -step true",
                  "    -high_precision true", "    -user_punch true",
                  "USER_PUNCH 1", "    -headings " + " ".join(columns), "    -start"])
    lines.extend(f"    {10*(i+1)} {line}" for i,line in enumerate(basic))
    lines.extend(["    -end", "SAVE solution 1", "SAVE gas_phase 1",
                  "SAVE equilibrium_phases 1", "END", "DUMP",
                  "    -file equilibrium.dmp", "    -solution 1",
                  "    -gas_phase 1", "    -equilibrium_phases 1", "END"])
    return "\n".join(lines)+"\n", columns


def run_closed_parcel(state: dict, *, executable: Path, database: Path, output: Path,
                      target_pressure_atm: float | None = None,
                      target_temperature_k: float | None = None,
                      checkpoint: dict | None = None) -> dict:
    raw = None if checkpoint is None else load_checkpoint(checkpoint,database,executable)
    case_text, columns = build_case(state, target_pressure_atm=target_pressure_atm,
                                    target_temperature_k=target_temperature_k,raw_state=raw,
                                    gas_updates=None if checkpoint is None else checkpoint.get("gas_updates"))
    expected = {e: float(v) for e,v in state["expected_element_mol"].items()}
    relative = float(state["element_relative_tolerance"])
    absolute = float(state["element_absolute_tolerance_mol"])
    # Validate tolerances before launching the engine.
    if not isfinite(relative) or not 0 < relative < 1 or not isfinite(absolute) or absolute < 0:
        raise ValueError("Invalid elemental closure tolerance")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    case = output / "parcel.pqi"
    case.write_text(case_text, encoding="utf-8")
    result = run_reaction(executable=executable, database=database, case=case,
                          selected_name="phases.sel", columns=columns, output=output/"native")
    if len(result["history"]) != 1:
        raise ValueError("Expected exactly one closed parcel reaction")
    values = result["history"][0]["values"]
    balance = phase_balance(values, expected, relative=relative, absolute_mol=absolute)
    if values["gas_pressure_atm"] <= 0 or values["water_kg"] <= 0:
        raise ValueError("Require a surviving gas and aqueous phase")
    gas_mol = {name: values[f"gas_mol_{i}"] for i,name in
               enumerate(sorted(state["initial_gas_partial_pressure_atm"]))}
    if any(not isfinite(v) or v < 0 for v in gas_mol.values()) or fsum(gas_mol.values()) <= 0:
        raise ValueError("Invalid or absent native gas phase")
    if target_temperature_k is not None and not isclose(
            values["temperature_k"], target_temperature_k, rel_tol=1e-9, abs_tol=1e-8):
        raise ValueError("Native reaction temperature differs from requested target")
    saved = output/"native/equilibrium.dmp"
    restart_text(saved.read_text(encoding="utf-8"))
    evidence = {"file":file_provenance(saved),"database":result["inputs"]["database"],
                "executable":result["inputs"]["executable"]}
    report = {"state": state, "target_pressure_atm": target_pressure_atm,
              "checkpoint":evidence,"restart_input":checkpoint,
              "temperature_k": values["temperature_k"], "gas_mol": gas_mol,
              "native": file_provenance(output/"native/summary.json"),
              "element_balance": balance, "gas_pressure_atm": values["gas_pressure_atm"],
              "water_kg": values["water_kg"], "ph_final": values["ph_final"],
              "limitations": ["Closed finite chemical parcel with fixed volume or explicitly imposed equilibrium pressure.",
                              "Only independently supplied elemental budgets are certified numerically.",
                              "Native database defines activity and gas EOS; independently qualify P/T and phases.",
                              "Initial pH/pe and gas partial pressures define a native initialization, not arbitrary bulk equilibrium.",
                              "No transport, reaction rates, or hydrostatic atmosphere coupling inferred."]}
    write_json(output/"summary.json", report)
    return report
