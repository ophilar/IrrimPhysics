from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence


@dataclass(frozen=True)
class PhysicalParameters:
    """World-agnostic physical inputs.

    Engine-specific parameters belong in engine rather than in story/canon fields.
    """

    planet_mass_earth: float
    planet_radius_earth: float
    initial_semimajor_axis_au: float
    water_mass_fraction: float = 0.0
    star_initial_mass_solar: float = 1.0
    engine: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PhysicalState:
    time_gyr: float
    values: Mapping[str, float | bool | str]


@dataclass(frozen=True)
class PhysicalHistory:
    parameters: PhysicalParameters
    states: Sequence[PhysicalState]
    model_name: str
    model_version: str
    metadata: Mapping[str, Any] = field(default_factory=dict)


class Simulator(Protocol):
    """Pure physical forward model.

    A simulator receives physical parameters and returns physical history.
    It must not depend on story requirements or desired outcomes.
    """

    def simulate(self, parameters: PhysicalParameters) -> PhysicalHistory:
        ...
