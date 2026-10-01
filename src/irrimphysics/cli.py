from __future__ import annotations

import argparse
import json
from pathlib import Path

from irrimphysics.climate import load_epochs, run_selected_exoplasim_epochs
from irrimphysics.config import load_scenario, resolve_repo_path
from irrimphysics.pipeline import run_forward


def main() -> None:
    parser = argparse.ArgumentParser(prog="irrimphysics")
    sub = parser.add_subparsers(dest="command", required=True)

    fwd = sub.add_parser("forward", help="Run physical forward pipeline")
    fwd.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    fwd.add_argument("--no-vplanet", action="store_true")

    climate = sub.add_parser("climate", help="Run selected climate epochs")
    climate.add_argument("--scenario", default="scenarios/aethel/physical.yaml")
    climate.add_argument("--engine", choices=["exoplasim"], default="exoplasim")

    args = parser.parse_args()
    root = Path.cwd()

    if args.command == "forward":
        result = run_forward(
            args.scenario, repo_root=root, run_vplanet=not args.no_vplanet
        )
        print(json.dumps(result, indent=2))
        return

    cfg = load_scenario(resolve_repo_path(args.scenario, root))
    out = resolve_repo_path(cfg.execution.output_root, root)
    epochs = load_epochs(out / "epochs.json")
    result = run_selected_exoplasim_epochs(cfg, epochs, out / "exoplasim")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
