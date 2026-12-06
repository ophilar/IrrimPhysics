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
from irrimphysics.plotting import plot_forward_outputs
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

    args = parser.parse_args()
    root = Path.cwd()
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
