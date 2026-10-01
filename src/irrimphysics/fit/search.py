from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Sequence

import numpy as np
from scipy.optimize import differential_evolution

from irrimphysics.model import PhysicalHistory, PhysicalParameters, Simulator
from .requirements import Requirement


@dataclass(frozen=True)
class Parameter:
    name: str
    minimum: float
    maximum: float


@dataclass(frozen=True)
class SearchProblem:
    base: PhysicalParameters
    parameters: Sequence[Parameter]
    requirements: Sequence[Requirement]


@dataclass(frozen=True)
class SearchResult:
    parameters: PhysicalParameters
    history: PhysicalHistory
    objective: float
    violations: dict[str, float]
    success: bool


def _with_values(base, dimensions, values):
    updates = {d.name: float(v) for d, v in zip(dimensions, values, strict=True)}
    unknown = set(updates) - set(base.__dataclass_fields__)
    if unknown:
        raise ValueError(f"Unknown PhysicalParameters fields: {sorted(unknown)}")
    return replace(base, **updates)


def search(
    simulator: Simulator,
    problem: SearchProblem,
    *,
    seed: int | None = 0,
    maxiter: int = 200,
) -> SearchResult:
    """Fit parameters to requirements by repeatedly calling a pure simulator."""

    bounds = [(p.minimum, p.maximum) for p in problem.parameters]

    def objective(x: np.ndarray) -> float:
        params = _with_values(problem.base, problem.parameters, x)
        history = simulator.simulate(params)
        violations = [r.violation(history) for r in problem.requirements]
        return float(np.dot(violations, violations))

    result = differential_evolution(
        objective,
        bounds=bounds,
        seed=seed,
        maxiter=maxiter,
        polish=True,
    )

    params = _with_values(problem.base, problem.parameters, result.x)
    history = simulator.simulate(params)
    violations = {r.name: r.violation(history) for r in problem.requirements}
    score = float(sum(v * v for v in violations.values()))
    return SearchResult(
        parameters=params,
        history=history,
        objective=score,
        violations=violations,
        success=all(v == 0.0 for v in violations.values()),
    )
