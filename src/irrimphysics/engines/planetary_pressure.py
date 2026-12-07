"""Native PHREEQC fixed-pressure iteration against atmospheric column weight."""
from pathlib import Path

from irrimphysics.engines.closed_parcel import run_closed_parcel
from irrimphysics.engines.planetary_parcel import parcel_projection, require_pressure_match, PA_PER_ATM
from irrimphysics.engines.pressure_root import solve_pressure
from irrimphysics.io import write_json
from irrimphysics.provenance import file_provenance


def solve_planetary_parcel(cfg, state, ledger, plan, *, executable: Path, database: Path, output: Path,
                           target_temperature_k: float | None = None, checkpoint: dict | None = None):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    inputs = {"executable": file_provenance(executable), "database": file_provenance(database)}
    report = {"state": state, "plan": plan, "inputs": inputs, "complete": False, "trials": []}
    write_json(output/"summary.json", report)

    def evaluate(target):
        if any(file_provenance(p) != inputs[k] for k,p in
               (("executable",executable),("database",database))):
            raise ValueError("Native input changed between pressure trials")
        directory = output / f"trial_{len(report['trials']):04d}"
        parcel = run_closed_parcel(state, executable=executable, database=database,
                                   output=directory, target_pressure_atm=target/PA_PER_ATM,
                                   target_temperature_k=target_temperature_k,checkpoint=checkpoint)
        candidate = parcel_projection(cfg, parcel, ledger, plan)
        candidate["chemical_state"] = parcel
        report["trials"].append({"target_pressure_pa": target,
                                  "native_pressure_pa": candidate["native_pressure_pa"],
                                  "hydrostatic_pressure_pa": candidate["hydrostatic_pressure_pa"],
                                  "element_residual_kg": candidate["element_residual_kg"],
                                  "parcel": file_provenance(directory/"summary.json")})
        write_json(output/"summary.json", report)
        return candidate

    tolerance = float(plan["pressure_relative_tolerance"])
    target, result = solve_pressure(evaluate, plan["pressure_bracket_pa"],
                                     pressure_rtol=tolerance, max_evaluations=plan["max_evaluations"])
    require_pressure_match(result, tolerance)
    report.update({"complete": True, "target_pressure_pa": target, "qualification": result,
                   "limitations": ["Fixed-temperature replicated parcel model; no vertical structure.",
                                   "Native initialization is identical for all trials; independent elemental closure is required.",
                                   "A bracketed root is not evidence of uniqueness or dynamical stability.",
                                   "Candidate redistribution only; the ledger is not mutated."]})
    write_json(output/"summary.json", report)
    return report
