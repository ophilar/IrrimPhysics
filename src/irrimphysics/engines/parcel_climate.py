"""Conditional planetary pressure–temperature–chemistry coupling."""
from math import isfinite
from pathlib import Path

from irrimphysics.engines.climate_carbon import agni_context, run_agni_boundary
from irrimphysics.engines.parcel_gas import gas_mixture
from irrimphysics.engines.planetary_pressure import solve_planetary_parcel
from irrimphysics.io import write_json
from irrimphysics.provenance import file_provenance


def couple_parcel(cfg, epoch, state, ledger, plan, *, root: Path, julia: Path,
                  executable: Path, database: Path, output: Path, checkpoint: dict | None = None):
    controls = plan["climate"]
    temperature = float(controls["initial_temperature_k"])
    lo, hi = map(float, controls["temperature_bounds_k"])
    relaxation = float(controls["relaxation"])
    cap = controls["max_iterations"]
    heat = float(controls["internal_heat_flux_w_m2"])
    tolerance = controls["tolerances"]
    keys = {"temperature_k", "pressure_relative", "vmr_absolute"}
    if (not all(isfinite(v) for v in (temperature,lo,hi,relaxation,heat))
            or not 0 < lo <= temperature <= hi or lo == hi
            or not 0 < relaxation <= 1 or type(cap) is not int or cap < 1 or heat < 0
            or set(tolerance) != keys or any(not isfinite(v) or v <= 0 for v in tolerance.values())
            or not controls["interior_source"].strip() or not controls["spectral_source"].strip()):
        raise ValueError("Invalid explicit climate coupling controls")
    if float(plan["age_yr"]) != epoch["age_yr"]:
        raise ValueError("Climate forcing and ledger epoch differ")
    allowed = controls["qualified_spectral_species"]
    if not allowed or len(set(allowed)) != len(allowed) or "H2O" not in allowed:
        raise ValueError("Require explicitly qualified wet-atmosphere spectral species")
    root, julia, script, engine, inputs = agni_context(root,julia)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"scenario":cfg.name,"epoch":epoch,"state":state,"plan":plan,
              "engine":engine,"inputs":inputs,"history":[],"converged":False,
              "limitations":["Replicated finite chemical parcels at the surface; fixed initial inventory at every trial.",
                             "Existing AGNI radiative-convective wet atmosphere options and blackbody stellar spectrum.",
                             "Boundary pressure and gas composition must agree with chemical equilibrium.",
                             "No full vertical elemental inventory, deep ocean or time evolution is solved.",
                             "Convergence is numerical, not stability or physical qualification."]}
    write_json(output/"summary.json",report)
    for i in range(cap):
        if not lo <= temperature <= hi:
            raise ValueError("Temperature iteration left declared physical bounds")
        directory = output/f"iteration_{i:03d}"
        directory.mkdir()
        chemistry = solve_planetary_parcel(cfg,state,ledger,plan,executable=executable,
            database=database,output=directory/"chemistry",target_temperature_k=temperature,
            checkpoint=checkpoint)
        candidate = chemistry["qualification"]
        chemical = candidate["chemical_state"]
        composition = gas_mixture(chemical["gas_mol"],chemical["element_balance"],
            relative=float(state["element_relative_tolerance"]),
            absolute_mol=float(state["element_absolute_tolerance_mol"]))
        vmr = composition["vmr"]
        if not set(k for k,v in vmr.items() if v>0).issubset(allowed) or vmr.get("H2O",0) <= 0:
            raise ValueError("Gas phase outside qualified wet AGNI spectral domain")
        pressure = candidate["hydrostatic_pressure_pa"]
        native, evidence = run_agni_boundary(cfg,epoch,root=root,julia=julia,script=script,
            directory=directory,heat=heat,vmr={k:v for k,v in vmr.items() if v>0},
            pressure_pa=pressure,temperature=temperature)
        residual = {"temperature_k":abs(native["temperature_k"]-temperature),
                    "pressure_relative":abs(native["pressure_pa"]/pressure-1),
                    "vmr_absolute":max(abs(native["lowest_cell_vmr"].get(k,0)-vmr.get(k,0))
                                       for k in set(vmr)|set(native["lowest_cell_vmr"]))}
        node = {"temperature_trial_k":temperature,"chemistry":file_provenance(directory/"chemistry/summary.json"),
                "composition":composition,"native":native,"residuals":residual,**evidence}
        report["history"].append(node)
        report["converged"] = all(residual[k]<=tolerance[k] for k in keys)
        if report["converged"]:
            report["qualification"] = candidate
        write_json(output/"summary.json",report)
        if report["converged"]:
            return report
        temperature += relaxation*(native["temperature_k"]-temperature)
    raise RuntimeError("Planetary temperature–pressure coupling did not meet declared tolerances")
