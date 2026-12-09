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


def benchmark(problem, evaluator, *, levels, budget, seed, invoke_search,
              invoke_feasible_search=None, constraint_prior_variance=None):
    if levels < 2 or budget < 1 or not problem.parameters:
        raise ValueError("Require at least two levels, positive budget and parameters")
    base = load_scenario(problem.base_scenario)
    if invoke_feasible_search is not None:
        if (constraint_prior_variance is None or not np.isfinite(constraint_prior_variance)
                or constraint_prior_variance <= 0 or not problem.requirements):
            raise ValueError("Require explicit positive constraint prior variance and intervals")
        if any(not np.isfinite([r.minimum, r.maximum, r.scale]).all()
               or r.minimum >= r.maximum or r.scale <= 0 for r in problem.requirements):
            raise ValueError("Require finite increasing constraints and positive scales")
        centers = [(r.minimum + r.maximum) / 2 for r in problem.requirements]
        bounds = [((r.minimum - c) / r.scale, (r.maximum - c) / r.scale)
                  for r, c in zip(problem.requirements, centers, strict=True)]
    dims = len(problem.parameters)
    grid_size = levels ** dims
    if budget > grid_size:
        raise ValueError("Budget exceeds distinct grid size")
    if grid_size > 4096:
        raise ValueError("Reference benchmark is limited to 4096 coordinates")
    catalogue = tuple(product(range(levels), repeat=dims))
    start = random.Random(seed).randrange(len(catalogue))

    def evaluate(coordinate):
        values = np.array([p.minimum + i / (levels - 1) * (p.maximum - p.minimum)
                           for p, i in zip(problem.parameters, coordinate, strict=True)])
        metrics = evaluator(apply_values(base, problem.parameters, values))
        violations = [r.violation(metrics) for r in problem.requirements]
        score = float(np.dot(violations, violations))
        if not np.isfinite(score) or score < 0:
            raise ValueError("Invalid measured objective")
        return score, metrics

    def covariance(a, b):
        return float(np.exp(-0.5 * sum(((x-y)/(levels-1)*2)**2
                    for x,y in zip(a,b,strict=True))))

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
                measurements[key] = evaluate(key)
            return measurements[key][0]

        def constraint_values(coordinate):
            measured(coordinate)
            _, metrics = measurements[tuple(coordinate)]
            return tuple((float(metrics[r.metric]) - c) / r.scale
                         for r, c in zip(problem.requirements, centers, strict=True))

        if method == "shared":
            # Both methods start from the same actual coordinate.
            result = invoke_search(catalogue, lambda key: 1 / (1 + measured(key)),
                covariance,
                evaluation_budget=budget, initial_index=start, timeout_seconds=30)
            reason = result["stopping"]["reason"]
        elif method == "shared_constraints":
            result = invoke_feasible_search(catalogue, constraint_values, covariance,
                bounds=bounds, prior_means=[0.0] * len(bounds),
                prior_variances=[constraint_prior_variance] * len(bounds),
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
        best = min(measurements, key=lambda key: measurements[key][0])
        first_feasible = next((i for i, (score, _) in enumerate(measurements.values(), 1)
                               if score == 0), None)
        return {"method": method, "initial_coordinate": catalogue[start], "seed": seed, "best_coordinate": best,
                "objective": measurements[best][0], "requirements_met": measurements[best][0] == 0,
                "first_feasible_evaluation": first_feasible,
                "actual_evaluations": len(measurements), "requests": requests,
                "wall_seconds": time.perf_counter()-begin, "termination": reason,
                "trace": [{"coordinate": key, "objective": score}
                          for key,(score, _) in measurements.items()]}

    results = [run("scipy_de"), run("shared")]
    if invoke_feasible_search is not None:
        results.append(run("shared_constraints"))
    matched = min(row["actual_evaluations"] for row in results)
    for row in results:
        row["matched_evaluations"] = matched
        row["matched_objective"] = min(t["objective"] for t in row["trace"][:matched])
    return results


def main():
    import fluxcommon_optimization
    from importlib.metadata import version

    search_catalogue = fluxcommon_optimization.search_catalogue

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--problem", type=Path, required=True)
    parser.add_argument("--levels", type=int, default=5)
    parser.add_argument("--budget", type=int, default=20)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0,1,2,3,4])
    parser.add_argument("--constraint-prior-variance", type=float,
                        help="Enable vector acquisition with an explicit prior variance in tolerance units")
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
        "constraint_prior_variance": args.constraint_prior_variance,
        "runs": [row for seed in args.seeds for row in benchmark(
            problem, screening_metrics, levels=args.levels, budget=args.budget,
            seed=seed, invoke_search=search_catalogue,
            invoke_feasible_search=(fluxcommon_optimization.search_feasible_catalogue
                                    if args.constraint_prior_variance is not None else None),
            constraint_prior_variance=args.constraint_prior_variance)],
    }
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
