from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from irrimphysics.agni import write_selected_agni_configs
from irrimphysics.climate import load_epochs, run_selected_exoplasim_epochs
from irrimphysics.config import load_scenario, resolve_repo_path
from irrimphysics.io import write_json
from irrimphysics.engines.rows import fit_iron_fraction_for_radius, run_rows
from irrimphysics.fit.evaluators import screening_metrics
from irrimphysics.fit.scenario import load_search_problem, search_scenario
from irrimphysics.pipeline import run_forward
from irrimphysics.validation import failed, validate_environment, validate_physics


def main() -> None:
    parser = argparse.ArgumentParser(prog="irrimphysics")
    sub = parser.add_subparsers(dest="command", required=True)

    fit_screen = sub.add_parser("fit-screening", help="Fit scenario against cheap physical screens")
    fit_screen.add_argument("--problem", default="problems/aethel.yaml")
    fit_screen.add_argument("--maxiter", type=int, default=200)

    val = sub.add_parser("validate", help="Validate scenario and local environment")
    val.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    val.add_argument("--environment", action="store_true")

    rows = sub.add_parser("rows", help="Evaluate a composition with ROWS")
    rows.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    rows.add_argument("--iron-wt-percent", type=float, required=True)
    rows.add_argument("--check-water-phases", action="store_true", help="Cross-check native ROWS water/ice nodes with SeaFreeze")

    rows_fit = sub.add_parser("rows-fit-radius", help="Fit iron fraction to the selected mass/radius/water")
    rows_fit.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    rows_fit.add_argument("--iron-min", type=float, default=5.0)
    rows_fit.add_argument("--iron-max", type=float, default=70.0)
    rows_fit.add_argument("--output", default=None)

    fwd = sub.add_parser("forward", help="Run physical forward pipeline")
    fwd.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    fwd.add_argument("--no-vplanet", action="store_true")

    orbit = sub.add_parser("orbit-check", help="Check MESA mass-loss orbit using AMUSE Hermite")
    orbit.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    orbit.add_argument("--start-age-yr", type=float, required=True)
    orbit.add_argument("--end-age-yr", type=float, required=True)
    orbit.add_argument("--steps", type=int, required=True)
    orbit.add_argument("--initial-true-anomaly-deg", type=float, required=True)

    ice = sub.add_parser("water-phase", help="Check basal water equilibrium phase with SeaFreeze")
    ice.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    ice.add_argument("--temperature-k", type=float, required=True)

    plot = sub.add_parser("plot", help="Plot forward physical outputs")
    plot.add_argument("--scenario", default="scenarios/aethel/physical.yaml")

    agni = sub.add_parser("agni-configs", help="Generate AGNI configs for selected epochs")
    agni.add_argument("--scenario", default="scenarios/aethel/physical.yaml")

    optical_state = sub.add_parser("export-optical-state", help="Export converged AGNI thermophysical cells for spectral opacity providers")
    optical_state.add_argument("--agni-native",type=Path,required=True)
    optical_state.add_argument("--output",type=Path,required=True)

    gas_tables = sub.add_parser("evaluate-gas-tables", help="Evaluate local monochromatic mixture tables on native AGNI layers")
    for name in ("agni-native","plan","wavelengths","output"):
        gas_tables.add_argument("--"+name,type=Path,required=True)
    gas_tables.add_argument("--max-table-bytes",type=int,required=True)
    gas_tables.add_argument("--max-gap-nm",type=float,required=True)

    scene_export = sub.add_parser("export-planet-scene", help="Export a physical spherical scene for DustPhysics")
    for name in ("scenario","epoch","profile","optics","output"):
        scene_export.add_argument("--"+name,type=Path,required=True)
    scene_export.add_argument("--agni-native",type=Path)
    scene_export.add_argument("--radial-cells",type=int)
    scene_export.add_argument("--max-radial-error",type=float)
    scene_export.add_argument("--gas-optics",type=Path)
    scene_export.add_argument("--stellar-spectrum",type=Path)
    scene_export.add_argument("--stellar-max-gap-nm",type=float)

    aerosol_plot = sub.add_parser("plot-aerosol", help="Plot a versioned aerosol optics, column or paired climate report")
    aerosol_plot.add_argument("--input", type=Path, required=True)
    aerosol_plot.add_argument("--output", type=Path, required=True)

    field_plot = sub.add_parser("plot-climate-map", help="Plot a native ExoPlaSim NPZ time sample")
    field_plot.add_argument("--input", type=Path, required=True)
    field_plot.add_argument("--output", type=Path, required=True)
    field_plot.add_argument("--variable", choices=["ts", "mmr"], required=True)
    field_plot.add_argument("--time-index", type=int, required=True)
    field_plot.add_argument("--level-index", type=int)

    aerosol = sub.add_parser("aerosol-column", help="Apply DustPhysics/SOCRATES optical properties to a prescribed atmospheric column")
    aerosol.add_argument("--bands", type=Path, required=True)
    aerosol.add_argument("--spectrum", type=Path, required=True)
    aerosol.add_argument("--column", type=Path, required=True)
    aerosol.add_argument("--output", type=Path, required=True)

    aa = sub.add_parser("agni-aerosol", help="Run an explicit aerosol-on AGNI atmospheric boundary")
    aa.add_argument("--scenario", required=True)
    for name in ("epoch", "state", "bundle", "julia", "output"):
        aa.add_argument("--"+name, type=Path, required=True)
    aa.add_argument("--mmr", type=float, required=True)

    ea = sub.add_parser("exoplasim-aerosol", help="Run an explicit aerosol-on or zero-aerosol control ExoPlaSim epoch")
    ea.add_argument("--scenario", required=True)
    for name in ("epoch", "bundle", "star", "output"):
        ea.add_argument("--"+name, type=Path, required=True)
    ea.add_argument("--mmr", type=float, required=True, help="Prescribed source mixing ratio; zero disables aerosol transport and radiation for a matched control")
    ea.add_argument("--bulk", choices=["N2", "H2", "CO2"], required=True)
    ea.add_argument("--timestep-minutes", type=float, required=True)
    ea.add_argument("--paired", action="store_true", help="Run matched clear and aerosol cases and compare balanced results")

    climate = sub.add_parser("climate", help="Run selected climate epochs")
    climate.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    climate.add_argument("--engine", choices=["exoplasim"], default="exoplasim")

    reference = sub.add_parser("proteus-reference", help="Run upstream CHILI Earth qualification")
    reference.add_argument("--checkout", type=Path, required=True)
    reference.add_argument("--executable", type=Path, required=True)
    reference.add_argument("--output", type=Path, required=True)
    reference.add_argument("--offline", action="store_true")

    comparison = sub.add_parser("chili-compare", help="Compare an Earth history with six CHILI models")
    comparison.add_argument("--candidate", type=Path, required=True)
    comparison.add_argument("--chili-checkout", type=Path, required=True)
    comparison.add_argument("--ages-yr", type=float, nargs="+", required=True)

    pp = sub.add_parser("planetprofile-reference", help="Run native PlanetProfile Europa interior benchmark")
    pp.add_argument("--python", type=Path, required=True, help="Interpreter in existing PlanetProfile environment")
    pp.add_argument("--output", type=Path, required=True)

    pp_epoch = sub.add_parser("planetprofile-epoch", help="Calculate thermal boundary targets and compare a candidate interior")
    pp_epoch.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    pp_epoch.add_argument("--interior-history", type=Path, required=True, help="Native VPLanet forward output")
    pp_epoch.add_argument("--age-yr", type=float, required=True)
    pp_epoch.add_argument("--profile", type=Path, help="Optional native PlanetProfile candidate output")

    pp_fit = sub.add_parser("planetprofile-fit", help="Fit shared salinity and per-epoch basal temperature with PlanetProfile")
    pp_fit.add_argument("--template", type=Path, required=True)
    pp_fit.add_argument("--epochs", type=Path, nargs="+", required=True)
    pp_fit.add_argument("--grid", type=Path, required=True)
    pp_fit.add_argument("--output", type=Path, required=True)
    pp_fit.add_argument("--max-evaluations", type=int, help="Cap native solver calls and enable adaptive search when below full grid size")
    pp_fit.add_argument("--seed", type=int, default=0)
    pp_fit.add_argument("--qualification-prior-variance", type=float,
                        help="Compare native SciPy and shared vector feasibility on one epoch")
    pp_fit.add_argument("--qualification-repo-root", type=Path,
                        help="Clean pinned IrrimPhysics checkout for qualification")

    photo = sub.add_parser("photochem-reference", help="Run the native Photochem Modern Earth reference")
    photo.add_argument("--checkout", type=Path, required=True)
    photo.add_argument("--output", type=Path, required=True)

    photo_epoch = sub.add_parser("photochem-epoch", help="Run chemistry with explicit epoch spectral and climate inputs")
    photo_epoch.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    photo_epoch.add_argument("--epoch-index", type=int, required=True)
    for name in ("settings", "mechanism", "spectrum", "column", "radii", "output"):
        photo_epoch.add_argument("--" + name, type=Path, required=True)
    photo_epoch.add_argument("--species", nargs="+", required=True)
    photo_epoch.add_argument("--spectrum-source", required=True)
    photo_epoch.add_argument("--column-source", required=True)

    coupled = sub.add_parser("photochem-coupled-reference", help="Run upstream coupled climate-chemistry benchmark")
    coupled.add_argument("--checkout", type=Path, required=True)
    coupled.add_argument("--output", type=Path, required=True)

    escape_ref = sub.add_parser("escape-reference", help="Run upstream VPLanet Venus water-loss regression")
    escape_ref.add_argument("--checkout", type=Path, required=True)
    escape_ref.add_argument("--output", type=Path, required=True)

    wind = sub.add_parser("wind-erosion", help="Screen stellar wind entrainment along the MESA history")
    wind.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    wind.add_argument("--efficiencies", type=float, nargs="+", required=True)
    wind.add_argument("--output", type=Path, required=True)

    xuv = sub.add_parser("xuv-escape", help="Evaluate conditional native ZEPHYRUS escape")
    xuv.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    xuv.add_argument("--history", type=Path, required=True)
    xuv.add_argument("--source", required=True)
    xuv.add_argument("--efficiencies", type=float, nargs="+", required=True)
    xuv.add_argument("--absorption-radius-ratio", type=float, required=True)
    xuv.add_argument("--output", type=Path, required=True)

    dispatch = sub.add_parser("escape-dispatch", help="Evaluate native composition-dependent escape at one epoch")
    dispatch.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    dispatch.add_argument("--age-yr", type=float, required=True)
    for name in ("profile", "xuv", "settings", "output"):
        dispatch.add_argument("--" + name, type=Path, required=True)
    dispatch.add_argument("--profile-source", required=True)
    dispatch.add_argument("--xuv-source", required=True)
    dispatch.add_argument("--equilibrium-temperature-k", type=float, required=True)
    dispatch.add_argument("--interior-flux-w-m2", type=float, required=True)
    dispatch.add_argument("--opacity-m2-kg", type=float, required=True)

    reservoir = sub.add_parser("reservoir-evolution", help="Integrate explicit elemental transfer histories")
    reservoir.add_argument("--problem", type=Path, required=True)
    reservoir.add_argument("--output", type=Path, required=True)

    partition = sub.add_parser("proteus-partitions", help="Inspect native CALLIOPE volatile partition histories")
    partition.add_argument("--helpfile", type=Path, required=True)
    partition.add_argument("--config", type=Path, required=True)
    partition.add_argument("--output", type=Path, required=True)

    geochem = sub.add_parser("phreeqc-reaction", help="Run native aqueous geochemical reaction case")
    for name in ("executable", "database", "case", "output"):
        geochem.add_argument("--" + name, type=Path, required=True)
    geochem.add_argument("--selected-name", required=True)
    geochem.add_argument("--columns", nargs="+", required=True)
    geochem.add_argument("--reference", type=Path)

    eruption = sub.add_parser("volcanic-pressure", help="Compare surface and seafloor exsolution at explicit magma conditions")
    eruption.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    eruption.add_argument("--event", type=Path, required=True)
    eruption.add_argument("--output", type=Path, required=True)

    weathering = sub.add_parser("weathering", help="Evaluate native PACMAN silicate weathering at one epoch")
    weathering.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    weathering.add_argument("--checkout", type=Path, required=True)
    weathering.add_argument("--state", type=Path, required=True)
    weathering.add_argument("--output", type=Path, required=True)

    carbonate = sub.add_parser("carbonate-equilibrium", help="Solve finite atmosphere and surface ocean carbon partition")
    carbonate.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    carbonate.add_argument("--state", type=Path, required=True)
    carbonate.add_argument("--output", type=Path, required=True)

    coupling = sub.add_parser("climate-carbon", help="Iterate native AGNI and surface carbonate equilibrium")
    coupling.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    coupling.add_argument("--epoch-index", type=int, required=True)
    coupling.add_argument("--state", type=Path, required=True)
    coupling.add_argument("--julia", type=Path, required=True)
    coupling.add_argument("--output", type=Path, required=True)
    coupling.add_argument("--max-iterations", type=int, required=True)
    coupling.add_argument("--relaxation", type=float, required=True)
    coupling.add_argument("--tolerances", type=Path, required=True)

    trajectory = sub.add_parser("climate-carbon-history", help="Evaluate climate–carbon equilibria along a conserved reservoir history")
    trajectory.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    for name in ("ledger", "plan", "julia", "output"):
        trajectory.add_argument("--" + name, type=Path, required=True)

    feedback = sub.add_parser("carbon-feedback", help="Advance a carbon-only ledger with native climate and weathering feedback")
    feedback.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    for name in ("plan", "julia", "pacman", "output"):
        feedback.add_argument("--" + name, type=Path, required=True)

    column = sub.add_parser("agni-column", help="Export converged AGNI pressure–temperature–diffusion and composition")
    column.add_argument("--native", type=Path, required=True)
    column.add_argument("--output", type=Path, required=True)
    column.add_argument("--kzz-floor-m2-s", type=float, required=True)
    column.add_argument("--diffusion-source", required=True)

    gas_equilibrium = sub.add_parser("gas-equilibrium", help="Derive a candidate gas composition from elemental stocks")
    gas_equilibrium.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    for name in ("state", "mechanism", "output"):
        gas_equilibrium.add_argument("--" + name, type=Path, required=True)

    parcel = sub.add_parser("closed-parcel", help="Solve finite PHREEQC gas–aqueous–mineral equilibrium")
    for name in ("state", "executable", "database", "output"):
        parcel.add_argument("--" + name, type=Path, required=True)

    planetary_parcel = sub.add_parser("qualify-parcel", help="Check finite parcel equilibrium against planetary pressure and stocks")
    planetary_parcel.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    for name in ("parcel", "ledger", "plan", "output"):
        planetary_parcel.add_argument("--" + name, type=Path, required=True)

    pressure_solve = sub.add_parser("solve-planetary-parcel", help="Iterate finite parcel chemistry to hydrostatic pressure closure")
    pressure_solve.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    for name in ("state", "ledger", "plan", "executable", "database", "output"):
        pressure_solve.add_argument("--" + name, type=Path, required=True)

    pclimate = sub.add_parser("planetary-parcel-climate", help="Couple finite parcel chemistry with native climate")
    pclimate.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    for name in ("state", "ledger", "plan", "executable", "database", "julia", "output"):
        pclimate.add_argument("--" + name, type=Path, required=True)

    parcel_evolution = sub.add_parser("planetary-parcel-evolution", help="Advance conserved multiphase inventories across climate epochs")
    parcel_evolution.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    for name in ("plan", "executable", "database", "julia", "output"):
        parcel_evolution.add_argument("--" + name, type=Path, required=True)

    args = parser.parse_args()
    root = Path.cwd()
    if args.command == "agni-aerosol":
        from irrimphysics.engines.aerosol import run_agni_aerosol
        cfg = load_scenario(args.scenario)
        print(json.dumps(run_agni_aerosol(cfg, json.loads(args.epoch.read_text()),
              json.loads(args.state.read_text()), root, args.julia, args.bundle,
              args.mmr, args.output), indent=2))
        return
    if args.command == "exoplasim-aerosol":
        from irrimphysics.climate import run_exoplasim_epoch, run_exoplasim_aerosol_pair
        cfg = load_scenario(args.scenario)
        run = run_exoplasim_aerosol_pair if args.paired else run_exoplasim_epoch
        result = run(cfg, json.loads(args.epoch.read_text(encoding="utf-8")),
              args.output, aerosol={"bundle": args.bundle, "star": args.star,
              "mmr": args.mmr, "bulk": args.bulk, "timestep_minutes": args.timestep_minutes})
        print(json.dumps(result, indent=2, allow_nan=False))
        return

    if args.command == "export-optical-state":
        from irrimphysics.engines.agni_column import export_optical_state
        export_optical_state(args.agni_native,args.output)
        print(args.output)
        return
    if args.command == "evaluate-gas-tables":
        from irrimphysics.engines.gas_tables import build_gas_optics
        build_gas_optics(args.agni_native,args.plan,args.wavelengths,args.output,
                         max_table_bytes=args.max_table_bytes,max_gap_nm=args.max_gap_nm)
        print(args.output)
        return
    if args.command == "export-planet-scene":
        from irrimphysics.engines.scene import export_planet_scene
        export_planet_scene(args.scenario,args.epoch,args.profile,args.optics,args.output,
                            agni_native=args.agni_native,radial_cells=args.radial_cells,
                            max_radial_error=args.max_radial_error,gas_optics=args.gas_optics,
                            stellar_spectrum=args.stellar_spectrum,stellar_max_gap_nm=args.stellar_max_gap_nm)
        print(args.output)
        return
    if args.command == "plot-aerosol":
        from irrimphysics.plotting import plot_aerosol_report
        print(plot_aerosol_report(args.input, args.output))
        return
    if args.command == "plot-climate-map":
        from irrimphysics.plotting import plot_exoplasim_field
        print(plot_exoplasim_field(args.input, args.output, variable=args.variable,
                                    time_index=args.time_index, level_index=args.level_index))
        return

    if args.command == "aerosol-column":
        from irrimphysics.engines.aerosol import evaluate_column
        print(json.dumps(evaluate_column(args.bands, args.spectrum, args.column, args.output), indent=2))
        return

    if args.command == "closed-parcel":
        from irrimphysics.engines.closed_parcel import run_closed_parcel

        print(json.dumps(run_closed_parcel(json.loads(args.state.read_text(encoding="utf-8")),
                         executable=args.executable, database=args.database, output=args.output), indent=2))
        return

    if args.command == "phreeqc-reaction":
        from irrimphysics.engines.phreeqc import run_reaction

        result = run_reaction(executable=args.executable, database=args.database,
                              case=args.case, selected_name=args.selected_name,
                              columns=args.columns, output=args.output, reference=args.reference)
        print(json.dumps({"output": str(args.output), "final": result["history"][-1],
                          "reference_difference": result.get("peak_absolute_reference_difference")}, indent=2))
        return
    if args.command == "agni-column":
        from irrimphysics.engines.agni_column import export_column

        print(json.dumps(export_column(args.native, args.output,
                         kzz_floor_m2_s=args.kzz_floor_m2_s,
                         diffusion_source=args.diffusion_source), indent=2))
        return

    if args.command == "proteus-partitions":
        from irrimphysics.engines.proteus_partition import inspect_partition_history

        result = inspect_partition_history(args.helpfile, args.config)
        write_json(args.output, result)
        print(json.dumps({"output": str(args.output),
                          "peak_absolute_partition_residual_kg": result["peak_absolute_partition_residual_kg"],
                          "final": result["history"][-1]}, indent=2))
        return
    if args.command == "reservoir-evolution":
        from irrimphysics.physics.reservoirs import evolve_reservoirs
        from irrimphysics.provenance import file_provenance

        from irrimphysics.engines.volcanism import expand_volcanism, native_provenance

        from irrimphysics.engines.escape_ledger import expand_escape

        problem, volcanism = expand_volcanism(json.loads(args.problem.read_text(encoding="utf-8")))
        problem, escape = expand_escape(problem, base=args.problem.resolve().parent)
        result = evolve_reservoirs(problem)
        if escape:
            result["native_escape"] = escape
        if volcanism:
            result["volcanism"] = volcanism
            result["volcanic_engine"] = native_provenance()
        result["input"] = file_provenance(args.problem)
        write_json(args.output, result)
        print(json.dumps({"output": str(args.output), "final": result["history"][-1]}, indent=2))
        return
    if args.command == "escape-reference":
        from irrimphysics.engines.escape_reference import run_escape_reference

        print(json.dumps(run_escape_reference(args.checkout, args.output), indent=2))
        return
    if args.command == "photochem-coupled-reference":
        from irrimphysics.engines.photochem_coupled import run_coupled_reference

        print(json.dumps(run_coupled_reference(args.checkout, args.output), indent=2))
        return
    if args.command == "photochem-reference":
        from irrimphysics.engines.photochem_reference import run_earth_reference

        print(json.dumps(run_earth_reference(args.checkout, args.output), indent=2))
        return
    if args.command == "planetprofile-fit":
        from irrimphysics.engines.planetprofile_fit import fit_native_epochs

        result = fit_native_epochs(args.template, args.epochs, args.grid, args.output,
                                   max_evaluations=args.max_evaluations, seed=args.seed,
                                   qualification_prior_variance=args.qualification_prior_variance,
                                   qualification_repo_root=args.qualification_repo_root)
        if args.qualification_prior_variance is not None:
            print(json.dumps({"scope": result["scope"], "runs": [
                {k: v for k, v in run.items() if k != "trials"} for run in result["runs"]],
                "output": str(args.output)}, indent=2))
            return
        print(json.dumps({"planned_evaluations": result["planned_evaluations"],
                          "actual_evaluations": result["actual_evaluations"],
                          "termination_reason": result["termination_reason"],
                          "best": result["best"], "output": str(args.output)}, indent=2))
        return
    if args.command == "planetprofile-reference":
        from irrimphysics.engines.planetprofile import run_europa_reference

        print(json.dumps(run_europa_reference(args.python, args.output), indent=2))
        return
    if args.command == "chili-compare":
        from irrimphysics.engines.chili import compare_earth

        print(json.dumps(compare_earth(args.candidate, args.chili_checkout, args.ages_yr), indent=2))
        return
    if args.command == "proteus-reference":
        from irrimphysics.engines.proteus import run_earth_reference

        result = run_earth_reference(
            args.checkout, args.executable, args.output, offline=args.offline
        )
        print(json.dumps(result, indent=2))
        return
    if args.command == "fit-screening":
        problem = load_search_problem(resolve_repo_path(args.problem, root))
        result = search_scenario(
            problem,
            screening_metrics,
            maxiter=args.maxiter,
        )
        print(json.dumps({
            "scenario": result.scenario.model_dump(),
            "metrics": dict(result.metrics),
            "objective": result.objective,
            "violations": dict(result.violations),
            "success": result.success,
        }, indent=2))
        return

    cfg = load_scenario(resolve_repo_path(args.scenario, root))
    out = resolve_repo_path(cfg.execution.output_root, root)

    if args.command == "validate":
        checks = validate_physics(cfg)
        if args.environment:
            checks += validate_environment(cfg, root)
        print(json.dumps([asdict(x) for x in checks], indent=2))
        if failed(checks):
            raise SystemExit(2)
        return

    if args.command == "rows":
        if args.check_water_phases:
            from irrimphysics.engines.rows import evaluate_rows
            from irrimphysics.engines.seafreeze import compare_rows_water_profile
            from irrimphysics.provenance import engine_provenance, file_provenance

            result, profile = evaluate_rows(
                root / "vendor" / "rows",
                mass_earth=cfg.planet.mass_earth,
                total_iron_weight_fraction_percent=args.iron_wt_percent,
                water_mass_fraction=cfg.planet.water_mass_fraction,
            )
            print(json.dumps({
                "rows": asdict(result),
                "water_phase_comparison": compare_rows_water_profile(profile),
                "provenance": {
                    **engine_provenance(root),
                    "scenario": file_provenance(resolve_repo_path(args.scenario, root)),
                    "iron_weight_percent": args.iron_wt_percent,
                },
            }, indent=2))
            return
        result = run_rows(
            root / "vendor" / "rows",
            mass_earth=cfg.planet.mass_earth,
            total_iron_weight_fraction_percent=args.iron_wt_percent,
            water_mass_fraction=cfg.planet.water_mass_fraction,
        )
        print(json.dumps(asdict(result), indent=2))
        return

    if args.command == "rows-fit-radius":
        result = fit_iron_fraction_for_radius(
            root / "vendor" / "rows",
            mass_earth=cfg.planet.mass_earth,
            target_radius_earth=cfg.planet.radius_earth,
            water_mass_fraction=cfg.planet.water_mass_fraction,
            iron_bounds_percent=(args.iron_min, args.iron_max),
        )
        payload = asdict(result)
        if args.output:
            write_json(resolve_repo_path(args.output, root), payload)
        print(json.dumps(payload, indent=2))
        return

    if args.command == "forward":
        result = run_forward(
            args.scenario, repo_root=root, run_vplanet=not args.no_vplanet
        )
        print(json.dumps(result, indent=2))
        return

    if args.command == "escape-dispatch":
        from irrimphysics.engines.escape_dispatch import dispatch_epoch
        from irrimphysics.physics.stellar import load_mesa_history
        from irrimphysics.provenance import file_provenance

        result = dispatch_epoch(
            cfg, load_mesa_history(cfg, root), age_yr=args.age_yr, profile_path=args.profile,
            xuv_path=args.xuv, settings_path=args.settings, profile_source=args.profile_source,
            xuv_source=args.xuv_source, equilibrium_temperature_k=args.equilibrium_temperature_k,
            interior_flux_w_m2=args.interior_flux_w_m2, opacity_m2_kg=args.opacity_m2_kg,
        )
        result["mesa_track"] = file_provenance(resolve_repo_path(cfg.star.mesa_track, root))
        result["scenario_input"] = file_provenance(resolve_repo_path(args.scenario, root))
        write_json(args.output, result)
        print(json.dumps(result, indent=2))
        return

    if args.command == "xuv-escape":
        from irrimphysics.engines.xuv_escape import xuv_escape_screen
        from irrimphysics.physics.stellar import load_mesa_history
        from irrimphysics.provenance import file_provenance

        result = xuv_escape_screen(cfg, load_mesa_history(cfg, root), history=args.history,
                                   source=args.source, efficiencies=args.efficiencies,
                                   absorption_radius_ratio=args.absorption_radius_ratio)
        result["scenario"] = file_provenance(resolve_repo_path(args.scenario, root))
        result["mesa_track"] = file_provenance(resolve_repo_path(cfg.star.mesa_track, root))
        write_json(args.output, result)
        print(json.dumps({"output": str(args.output), "cases": [
            {k: v for k, v in case.items() if not isinstance(v, list)} for case in result["cases"]
        ]}, indent=2))
        return

    if args.command == "carbon-feedback":
        from irrimphysics.engines.carbon_feedback import run_feedback
        from irrimphysics.physics.epochs import select_physical_epochs
        from irrimphysics.physics.stellar import load_mesa_history
        from irrimphysics.provenance import file_provenance

        stellar = load_mesa_history(cfg, root)
        epochs = select_physical_epochs(stellar,
            cfg.climate.epoch_flux_targets_earth,
            deduplication_years=cfg.climate.epoch_deduplication_years)
        inputs = {name: file_provenance(path) for name, path in {
            "scenario": resolve_repo_path(args.scenario, root),
            "mesa_track": resolve_repo_path(cfg.star.mesa_track, root),
            "plan": args.plan}.items()}
        result = run_feedback(cfg, epochs, json.loads(args.plan.read_text(encoding="utf-8")),
                              stellar=stellar, root=root, julia=args.julia, pacman=args.pacman,
                              output=args.output, inputs=inputs)
        print(json.dumps({"complete": result["complete"], "epochs": len(result["history"]),
                          "output": str(args.output)}, indent=2))
        return

    if args.command == "climate-carbon-history":
        from irrimphysics.engines.climate_history import run_history
        from irrimphysics.physics.epochs import select_physical_epochs
        from irrimphysics.physics.stellar import load_mesa_history
        from irrimphysics.provenance import file_provenance

        epochs = select_physical_epochs(load_mesa_history(cfg, root),
            cfg.climate.epoch_flux_targets_earth,
            deduplication_years=cfg.climate.epoch_deduplication_years)
        inputs = {name: file_provenance(path) for name, path in {
            "scenario": resolve_repo_path(args.scenario, root),
            "mesa_track": resolve_repo_path(cfg.star.mesa_track, root),
            "ledger": args.ledger, "plan": args.plan}.items()}
        result = run_history(cfg, epochs, json.loads(args.ledger.read_text(encoding="utf-8")),
                             json.loads(args.plan.read_text(encoding="utf-8")), root=root,
                             julia=args.julia, output=args.output, inputs=inputs)
        print(json.dumps({"complete": result["complete"], "epochs": result["completed_epochs"],
                          "output": str(args.output)}, indent=2))
        return

    if args.command == "climate-carbon":
        from irrimphysics.engines.climate_carbon import couple_epoch
        from irrimphysics.physics.epochs import select_physical_epochs
        from irrimphysics.physics.stellar import load_mesa_history
        from irrimphysics.provenance import file_provenance

        epochs = select_physical_epochs(load_mesa_history(cfg, root),
            cfg.climate.epoch_flux_targets_earth,
            deduplication_years=cfg.climate.epoch_deduplication_years)
        if not 0 <= args.epoch_index < len(epochs):
            raise ValueError("Epoch index outside selected physical epochs")
        state = json.loads(args.state.read_text(encoding="utf-8"))
        state["input_provenance"] = {
            "scenario": file_provenance(resolve_repo_path(args.scenario, root)),
            "mesa_track": file_provenance(resolve_repo_path(cfg.star.mesa_track, root)),
            "state": file_provenance(args.state), "tolerances": file_provenance(args.tolerances)}
        result = couple_epoch(cfg, epochs[args.epoch_index], state, root=root,
                              julia=args.julia, output=args.output,
                              max_iterations=args.max_iterations, relaxation=args.relaxation,
                              tolerances=json.loads(args.tolerances.read_text(encoding="utf-8")))
        print(json.dumps({"converged": result["converged"], "iterations": len(result["history"]),
                          "output": str(args.output)}, indent=2))
        return

    if args.command == "planetary-parcel-evolution":
        from irrimphysics.engines.parcel_evolution import evolve_parcels
        from irrimphysics.physics.stellar import load_mesa_history
        from irrimphysics.provenance import file_provenance

        inputs = {"plan":file_provenance(args.plan),
                  "scenario":file_provenance(resolve_repo_path(args.scenario,root)),
                  "mesa_track":file_provenance(resolve_repo_path(cfg.star.mesa_track,root)),
                  "database":file_provenance(args.database),"executable":file_provenance(args.executable)}
        result = evolve_parcels(cfg,load_mesa_history(cfg,root),
            json.loads(args.plan.read_text(encoding="utf-8")),root=root,julia=args.julia,
            executable=args.executable,database=args.database,output=args.output,inputs=inputs)
        print(json.dumps({"complete":result["complete"],"epochs":len(result["history"]),
                          "output":str(args.output)},indent=2))
        return

    if args.command == "planetary-parcel-climate":
        from dataclasses import asdict
        from irrimphysics.engines.parcel_climate import couple_parcel
        from irrimphysics.physics.stellar import load_mesa_history, sample_stellar_state

        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        epoch = {"kind":"parcel_climate", **asdict(sample_stellar_state(
            load_mesa_history(cfg,root),float(plan["age_yr"])))}
        result = couple_parcel(cfg,epoch,json.loads(args.state.read_text(encoding="utf-8")),
            json.loads(args.ledger.read_text(encoding="utf-8")),plan,root=root,julia=args.julia,
            executable=args.executable,database=args.database,output=args.output)
        print(json.dumps({"converged":result["converged"],"iterations":len(result["history"]),
                          "output":str(args.output)},indent=2))
        return

    if args.command == "solve-planetary-parcel":
        from irrimphysics.engines.planetary_pressure import solve_planetary_parcel

        result = solve_planetary_parcel(cfg,
            json.loads(args.state.read_text(encoding="utf-8")),
            json.loads(args.ledger.read_text(encoding="utf-8")),
            json.loads(args.plan.read_text(encoding="utf-8")),
            executable=args.executable, database=args.database, output=args.output)
        print(json.dumps({"complete": result["complete"], "target_pressure_pa": result["target_pressure_pa"],
                          "output": str(args.output)}, indent=2))
        return

    if args.command == "qualify-parcel":
        from irrimphysics.engines.planetary_parcel import qualify_parcel
        from irrimphysics.provenance import file_provenance

        paths = {"parcel": args.parcel, "ledger": args.ledger, "plan": args.plan}
        result = qualify_parcel(cfg, **{k: json.loads(p.read_text(encoding="utf-8"))
                                        for k,p in paths.items()})
        result["inputs"] = {k:file_provenance(p) for k,p in paths.items()}
        result["inputs"]["scenario"] = file_provenance(resolve_repo_path(args.scenario,root))
        write_json(args.output,result)
        print(json.dumps(result,indent=2))
        return

    if args.command == "gas-equilibrium":
        from irrimphysics.engines.gas_equilibrium import equilibrate_inventory
        from irrimphysics.provenance import file_provenance

        result = equilibrate_inventory(cfg, json.loads(args.state.read_text(encoding="utf-8")),
                                       args.mechanism, args.output)
        result["inputs"] = {"state": file_provenance(args.state),
                            "scenario": file_provenance(resolve_repo_path(args.scenario, root))}
        write_json(args.output / "summary.json", result)
        print(json.dumps({"output": str(args.output), "pressure_pa": result["pressure_pa"],
                          "vmr": result["vmr"]}, indent=2))
        return

    if args.command == "carbonate-equilibrium":
        from irrimphysics.engines.carbonate import partition_carbon
        from irrimphysics.provenance import file_provenance

        result = partition_carbon(cfg, json.loads(args.state.read_text(encoding="utf-8")))
        result["inputs"] = {"scenario": file_provenance(resolve_repo_path(args.scenario, root)),
                            "state": file_provenance(args.state)}
        write_json(args.output, result)
        print(json.dumps(result, indent=2))
        return

    if args.command == "weathering":
        from irrimphysics.engines.weathering import evaluate_weathering
        from irrimphysics.provenance import file_provenance

        result = evaluate_weathering(cfg, json.loads(args.state.read_text(encoding="utf-8")), args.checkout)
        result["inputs"] = {"scenario": file_provenance(resolve_repo_path(args.scenario, root)),
                            "state": file_provenance(args.state)}
        write_json(args.output, result)
        print(json.dumps(result, indent=2))
        return

    if args.command == "volcanic-pressure":
        from irrimphysics.engines.volcanism import compare_eruption_pressures
        from irrimphysics.provenance import file_provenance

        result = compare_eruption_pressures(cfg, json.loads(args.event.read_text(encoding="utf-8")))
        result["scenario_input"] = file_provenance(resolve_repo_path(args.scenario, root))
        result["event_input"] = file_provenance(args.event)
        write_json(args.output, result)
        print(json.dumps({"output": str(args.output), "pressures": result["pressures"],
                          "ratios": result["seafloor_to_surface_gas_flux_ratio"]}, indent=2))
        return

    if args.command == "wind-erosion":
        from irrimphysics.physics.escape import wind_erosion_screen
        from irrimphysics.physics.stellar import load_mesa_history
        from irrimphysics.provenance import file_provenance

        result = wind_erosion_screen(cfg, load_mesa_history(cfg, root),
                                     entrainment_efficiencies=args.efficiencies)
        result["inputs"] = {
            "scenario": file_provenance(resolve_repo_path(args.scenario, root)),
            "mesa_track": file_provenance(resolve_repo_path(cfg.star.mesa_track, root)),
        }
        write_json(args.output, result)
        print(json.dumps({"output": str(args.output), "cases": [
            {k: v for k, v in case.items() if k != "history"} for case in result["cases"]
        ]}, indent=2))
        return

    if args.command == "photochem-epoch":
        from irrimphysics.engines.photochem_epoch import run_epoch

        print(json.dumps(run_epoch(
            cfg, root, epoch_index=args.epoch_index, settings=args.settings,
            mechanism=args.mechanism, spectrum=args.spectrum, column=args.column,
            radii=args.radii, species=args.species, spectrum_source=args.spectrum_source,
            column_source=args.column_source, output=args.output,
        ), indent=2))
        return

    if args.command == "planetprofile-epoch":
        from irrimphysics.constants import M_EARTH, R_EARTH
        from irrimphysics.engines.planetprofile import inspect_profile
        from irrimphysics.engines.planetprofile_epoch import compare_targets, sample_history
        from irrimphysics.engines.vplanet_output import load_interior_history
        from irrimphysics.physics.ocean import frozen_boundary_temperature_k
        from irrimphysics.physics.stellar import load_mesa_history
        from irrimphysics.provenance import file_provenance

        stellar = load_mesa_history(cfg, root)
        interior = load_interior_history(args.interior_history)
        age = args.age_yr
        flux = sample_history([s.age_yr for s in stellar], [s.irradiance_earth for s in stellar], age)
        heat = sample_history([s.age_yr for s in interior], [s.surface_heat_flux_w_m2 for s in interior], age)
        mass = cfg.planet.mass_earth * M_EARTH
        targets = {
            "M_kg": mass,
            "R_m": cfg.planet.radius_earth * R_EARTH,
            "MH2O_kg": mass * cfg.planet.water_mass_fraction,
            "Psurf_MPa": cfg.atmosphere.surface_pressure_bar / 10,
            "Tsurf_K": frozen_boundary_temperature_k(flux, heat, cfg),
            "qSurf_Wm2": heat,
        }
        result = {
            "scenario": cfg.name,
            "age_yr": age,
            "irradiance_earth": flux,
            "targets": targets,
            "provenance": {
                "scenario": file_provenance(resolve_repo_path(args.scenario, root)),
                "mesa_track": file_provenance(resolve_repo_path(cfg.star.mesa_track, root)),
                "interior_history": file_provenance(args.interior_history),
            },
            "limitations": [
                "Surface temperature is the existing frozen-boundary radiative screen, not a climate solution.",
                "VPLanet history must be from the specified physical candidate; a file fingerprint alone cannot verify that association.",
                "PlanetProfile candidates require explicit composition and thermal assumptions; comparison is not a time-dependent ocean simulation.",
                "Residuals have no invented acceptance tolerances.",
            ],
        }
        if args.profile:
            profile = inspect_profile(args.profile)
            result["candidate"] = profile
            result["residuals"] = compare_targets(targets, profile["physical_summary"])
            result["provenance"]["profile"] = file_provenance(args.profile)
        print(json.dumps(result, indent=2))
        return

    if args.command == "orbit-check":
        from irrimphysics.engines.amuse_orbit import check_mass_loss_orbit
        from irrimphysics.physics.stellar import load_mesa_history

        result = check_mass_loss_orbit(
            cfg, load_mesa_history(cfg, root),
            start_age_yr=args.start_age_yr,
            end_age_yr=args.end_age_yr,
            steps=args.steps,
            initial_true_anomaly_deg=args.initial_true_anomaly_deg,
        )
        print(json.dumps(result, indent=2))
        return

    if args.command == "water-phase":
        from irrimphysics.engines.seafreeze import basal_water_phase

        print(json.dumps(basal_water_phase(cfg, temperature_k=args.temperature_k), indent=2))
        return

    if args.command == "plot":
        from irrimphysics.plotting import plot_forward_outputs

        paths = plot_forward_outputs(out)
        print(json.dumps([str(x) for x in paths], indent=2))
        return

    epochs = load_epochs(out / "epochs.json")

    if args.command == "agni-configs":
        paths = write_selected_agni_configs(
            cfg,
            epochs,
            out / "coupled_history.csv",
            out / "agni" / "configs",
            repo_root=root,
        )
        print(json.dumps([str(x) for x in paths], indent=2))
        return

    result = run_selected_exoplasim_epochs(cfg, epochs, out / "exoplasim")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
