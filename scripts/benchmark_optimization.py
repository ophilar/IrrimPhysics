"""Compare shared Bayesian proposals with native SciPy DE on a frozen screening grid.

This benchmark does not change the production fitting path or physical inputs.
Run with the reviewed IrrimPhysics and FluxCommon environments.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from itertools import product
from pathlib import Path
import random
import subprocess
import time

import numpy as np
import scipy
from scipy.optimize import differential_evolution

from irrimphysics.config import load_scenario
from irrimphysics.fit.evaluators import screening_metrics
from irrimphysics.fit.scenario import apply_values, load_search_problem


def benchmark(problem, evaluator, *, levels, budget, seed, invoke_search):
    if levels < 2 or budget < 1 or not problem.parameters:
        raise ValueError("Require at least two levels, positive budget and parameters")
    base = load_scenario(problem.base_scenario)
    dims = len(problem.parameters)
    grid_size = levels ** dims
    if budget > grid_size:
        raise ValueError("Budget exceeds distinct grid size")
    if grid_size > 4096:
        raise ValueError("Reference benchmark is limited to 4096 coordinates")
    catalogue = tuple(product(range(levels), repeat=dims))
    start = random.Random(seed).randrange(len(catalogue))

    def objective(coordinate):
        values = np.array([p.minimum + i / (levels - 1) * (p.maximum - p.minimum)
                           for p, i in zip(problem.parameters, coordinate, strict=True)])
        metrics = evaluator(apply_values(base, problem.parameters, values))
        violations = [r.violation(metrics) for r in problem.requirements]
        score = float(np.dot(violations, violations))
        if not np.isfinite(score) or score < 0:
            raise ValueError("Invalid measured objective")
        return score

    def run(method):
        measurements = {}
        requests = 0
        begin = time.perf_counter()

        class BudgetExhausted(Exception):
            pass

        def measured(coordinate):
            nonlocal requests
            key = tuple(int(i) for i in coordinate)
            requests += 1
            if key not in measurements:
                if len(measurements) >= budget:
                    raise BudgetExhausted
                measurements[key] = objective(key)
            return measurements[key]

        if method == "shared":
            # Both methods start from the same actual coordinate.
            result = invoke_search(catalogue, lambda key: 1 / (1 + measured(key)),
                lambda a,b: float(np.exp(-0.5 * sum(((x-y)/(levels-1)*2)**2
                    for x,y in zip(a,b,strict=True)))),
                evaluation_budget=budget, initial_index=start, timeout_seconds=30)
            reason = result["stopping"]["reason"]
        else:
            measured(catalogue[start])
            if len(measurements) == budget:
                reason = "evaluation_budget"
            else:
                try:
                    native = differential_evolution(
                        measured, [(0,levels-1)] * dims, integrality=True,
                        x0=np.array(catalogue[start]), seed=seed,
                        maxiter=budget * 10, polish=False)
                    reason = str(native.message)
                except BudgetExhausted:
                    reason = "evaluation_budget"
        best = min(measurements, key=measurements.__getitem__)
        return {"method": method, "initial_coordinate": catalogue[start], "seed": seed, "best_coordinate": best,
                "objective": measurements[best], "requirements_met": measurements[best] == 0,
                "actual_evaluations": len(measurements), "requests": requests,
                "wall_seconds": time.perf_counter()-begin, "termination": reason,
                "trace": [{"coordinate": key, "objective": value}
                          for key,value in measurements.items()]}

    native, shared = run("scipy_de"), run("shared")
    matched = min(native["actual_evaluations"], shared["actual_evaluations"])
    for row in (native, shared):
        row["matched_evaluations"] = matched
        row["matched_objective"] = min(t["objective"] for t in row["trace"][:matched])
    return [native, shared]


def main():
    import fluxcommon_optimization
    from importlib.metadata import version

    search_catalogue = fluxcommon_optimization.search_catalogue

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--problem", type=Path, required=True)
    parser.add_argument("--levels", type=int, default=5)
    parser.add_argument("--budget", type=int, default=20)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0,1,2,3,4])
    args = parser.parse_args()
    problem = load_search_problem(args.problem)
    pin = subprocess.check_output(["git", "rev-parse", "HEAD:vendor/fluxcommon"], text=True).strip()
    checkout = subprocess.check_output(["git", "-C", "vendor/fluxcommon", "rev-parse", "HEAD"], text=True).strip()
    if pin != checkout or subprocess.check_output(["git", "-C", "vendor/fluxcommon", "status", "--porcelain", "--untracked-files=no"], text=True).strip():
        raise RuntimeError("FluxCommon must match the committed clean revision")
    package_source = Path("vendor/fluxcommon/packages/optimization")
    installed = Path(fluxcommon_optimization.__file__).resolve().parent
    for filename in ("__init__.py", "index.js", "bridge.mjs", "package.json"):
        if (package_source / filename).read_bytes() != (installed / filename).read_bytes():
            raise RuntimeError(f"Installed optimizer differs from pinned source: {filename}")
    report = {
        "scope": "discrete screening only",
        "problem_sha256": hashlib.sha256(args.problem.read_bytes()).hexdigest(),
        "scenario_sha256": hashlib.sha256(problem.base_scenario.read_bytes()).hexdigest(),
        "irrimphysics_commit": subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        "fluxcommon_commit": pin,
        "fluxcommon_python_version": version("fluxcommon-optimization"),
        "node_version": subprocess.check_output(["node", "--version"], text=True).strip(),
        "scipy": scipy.__version__, "numpy": np.__version__,
        "levels": args.levels, "evaluation_budget": args.budget,
        "runs": [row for seed in args.seeds for row in benchmark(
            problem, screening_metrics, levels=args.levels, budget=args.budget,
            seed=seed, invoke_search=search_catalogue)],
    }
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
