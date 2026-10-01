from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

import numpy as np
import yaml
from pydantic import BaseModel
from scipy.optimize import differential_evolution

from irrimphysics.config import ScenarioConfig, load_scenario


@dataclass(frozen=True)
class ScenarioParameter:
    path: str
    minimum: float
    maximum: float


@dataclass(frozen=True)
class MetricRange:
    name: str
    metric: str
    minimum: float
    maximum: float
    scale: float = 1.0

    def violation(self, metrics: Mapping[str, float]) -> float:
        value = float(metrics[self.metric])
        if value < self.minimum:
            return (self.minimum - value) / self.scale
        if value > self.maximum:
            return (value - self.maximum) / self.scale
        return 0.0


@dataclass(frozen=True)
class ScenarioSearchProblem:
    base_scenario: Path
    parameters: tuple[ScenarioParameter, ...]
    requirements: tuple[MetricRange, ...]


@dataclass(frozen=True)
class ScenarioSearchResult:
    scenario: ScenarioConfig
    metrics: Mapping[str, float]
    objective: float
    violations: Mapping[str, float]
    success: bool


Evaluator = Callable[[ScenarioConfig], Mapping[str, float]]


def _set_path(model: BaseModel, path: str, value: float) -> BaseModel:
    head, *tail = path.split(".")
    if not hasattr(model, head):
        raise ValueError(f"Unknown scenario path: {path}")
    if not tail:
        return model.model_copy(update={head: value})
    child = getattr(model, head)
    if not isinstance(child, BaseModel):
        raise ValueError(f"Non-model intermediate in scenario path: {path}")
    updated = _set_path(child, ".".join(tail), value)
    return model.model_copy(update={head: updated})


def apply_values(
    base: ScenarioConfig,
    parameters: tuple[ScenarioParameter, ...],
    values: np.ndarray,
) -> ScenarioConfig:
    current: BaseModel = base
    for parameter, value in zip(parameters, values, strict=True):
        current = _set_path(current, parameter.path, float(value))
    return ScenarioConfig.model_validate(current.model_dump())


def load_search_problem(path: str | Path) -> ScenarioSearchProblem:
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    base = Path(data["base_scenario"])
    if not base.is_absolute():
        base = (path.parent.parent / base).resolve() if not base.exists() else base.resolve()

    parameters = tuple(
        ScenarioParameter(
            path=name,
            minimum=float(bounds[0]),
            maximum=float(bounds[1]),
        )
        for name, bounds in data.get("search_parameters", {}).items()
    )
    requirements = tuple(
        MetricRange(
            name=item["name"],
            metric=item["metric"],
            minimum=float(item["range"][0]),
            maximum=float(item["range"][1]),
            scale=float(item.get("scale", 1.0)),
        )
        for item in data.get("requirements", [])
    )
    return ScenarioSearchProblem(base, parameters, requirements)


def search_scenario(
    problem: ScenarioSearchProblem,
    evaluator: Evaluator,
    *,
    seed: int | None = 0,
    maxiter: int = 200,
) -> ScenarioSearchResult:
    base = load_scenario(problem.base_scenario)
    bounds = [(p.minimum, p.maximum) for p in problem.parameters]

    def objective(values: np.ndarray) -> float:
        scenario = apply_values(base, problem.parameters, values)
        metrics = evaluator(scenario)
        violations = [r.violation(metrics) for r in problem.requirements]
        return float(np.dot(violations, violations))

    result = differential_evolution(
        objective,
        bounds=bounds,
        seed=seed,
        maxiter=maxiter,
        polish=True,
    )
    scenario = apply_values(base, problem.parameters, result.x)
    metrics = evaluator(scenario)
    violations = {r.name: r.violation(metrics) for r in problem.requirements}
    score = float(sum(v * v for v in violations.values()))
    return ScenarioSearchResult(
        scenario=scenario,
        metrics=metrics,
        objective=score,
        violations=violations,
        success=all(v == 0.0 for v in violations.values()),
    )
