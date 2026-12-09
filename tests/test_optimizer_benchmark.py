"""Benchmark-contract tests independent of the optional FluxCommon runtime."""
import importlib.util
from pathlib import Path

import pytest

from irrimphysics.fit.evaluators import screening_metrics
from irrimphysics.fit.scenario import load_search_problem

spec = importlib.util.spec_from_file_location(
    "benchmark_optimization", Path(__file__).resolve().parents[1] / "scripts" / "benchmark_optimization.py")
benchmark_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark_module)


def test_matching_evaluation_budget_and_measured_traces():
    problem = load_search_problem("problems/aethel.yaml")

    def reference_search(catalogue, evaluate, covariance, *, evaluation_budget,
                         initial_index, timeout_seconds):
        # Transport-independent test double; it does not claim Bayesian performance.
        assert covariance(catalogue[0], catalogue[0]) == 1.0
        order = [catalogue[initial_index], *(
            point for i, point in enumerate(catalogue) if i != initial_index)]
        for point in order[:evaluation_budget]:
            assert 0 <= evaluate(point) <= 1
        return {"stopping": {"reason": "evaluation_budget"}}

    results = benchmark_module.benchmark(
        problem, screening_metrics, levels=3, budget=5, seed=1,
        invoke_search=reference_search)
    native, shared = results
    assert native["initial_coordinate"] == shared["initial_coordinate"]
    assert native["trace"][0] == shared["trace"][0]
    for row in results:
        assert 1 <= row["actual_evaluations"] <= 5
        assert row["actual_evaluations"] == len(row["trace"])
        assert len({t["coordinate"] for t in row["trace"]}) == len(row["trace"])
        assert row["objective"] == min(t["objective"] for t in row["trace"])
        assert row["matched_objective"] == min(
            t["objective"] for t in row["trace"][:row["matched_evaluations"]])
    assert native["matched_evaluations"] == shared["matched_evaluations"]


def test_rejects_oversized_grid_before_allocation():
    problem = load_search_problem("problems/aethel.yaml")
    with pytest.raises(ValueError, match="4096"):
        benchmark_module.benchmark(problem, screening_metrics, levels=1000000,
                                   budget=5, seed=1, invoke_search=None)


def test_vector_method_uses_same_measured_budget_and_signed_metrics():
    problem = load_search_problem("problems/aethel.yaml")

    def scalar(catalogue, evaluate, covariance, *, evaluation_budget,
               initial_index, timeout_seconds):
        order = [catalogue[initial_index], *(
            point for i, point in enumerate(catalogue) if i != initial_index)]
        for point in order[:evaluation_budget]:
            evaluate(point)
        return {"stopping": {"reason": "evaluation_budget"}}

    observed = []
    def vector(catalogue, evaluate, covariance, *, bounds, prior_means,
               prior_variances, evaluation_budget, initial_index, timeout_seconds):
        assert bounds[0] == pytest.approx((-2, 2))
        assert prior_means == [0.0]
        assert prior_variances == [100.0]
        order = [catalogue[initial_index], *(
            point for i, point in enumerate(catalogue) if i != initial_index)]
        for point in order[:evaluation_budget]:
            observed.append(evaluate(point))
        return {"stopping": {"reason": "evaluation_budget"}}

    native, scalar_result, vector_result = benchmark_module.benchmark(
        problem, screening_metrics, levels=3, budget=5, seed=1,
        invoke_search=scalar, invoke_feasible_search=vector,
        constraint_prior_variance=100.0)
    assert vector_result["method"] == "shared_constraints"
    assert vector_result["trace"] == scalar_result["trace"]
    assert native["initial_coordinate"] == vector_result["initial_coordinate"]
    assert vector_result["actual_evaluations"] == 5
    for values, row in zip(observed, vector_result["trace"], strict=True):
        assert row["objective"] == pytest.approx(max(abs(values[0]) - 2, 0)**2)
