from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from irrimphysics.model import PhysicalHistory


class Requirement(Protocol):
    """Evaluates a physical history without altering the simulation."""

    name: str

    def violation(self, history: PhysicalHistory) -> float:
        ...


def final_value(history: PhysicalHistory, key: str) -> float:
    if not history.states:
        raise ValueError("History has no states.")
    value = history.states[-1].values[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{key!r} is not numeric.")
    return float(value)


@dataclass(frozen=True)
class RangeRequirement:
    name: str
    key: str
    minimum: float
    maximum: float
    scale: float = 1.0

    def violation(self, history: PhysicalHistory) -> float:
        value = final_value(history, self.key)
        if value < self.minimum:
            return (self.minimum - value) / self.scale
        if value > self.maximum:
            return (value - self.maximum) / self.scale
        return 0.0
