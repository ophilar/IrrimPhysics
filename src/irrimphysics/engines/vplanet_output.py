from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class InteriorState:
    age_yr: float
    mantle_temperature_k: float
    core_temperature_k: float
    radiogenic_power_w: float
    surface_heat_flux_w_m2: float


def find_forward_file(directory: str | Path, body_name: str) -> Path:
    directory = Path(directory)
    matches = sorted(directory.glob(f"*.{body_name}.forward"))
    if not matches:
        matches = sorted(directory.glob("*.forward"))
    if not matches:
        raise FileNotFoundError(f"No VPLanet .forward file in {directory}")
    return matches[0]


def load_interior_history(path: str | Path) -> list[InteriorState]:
    arr = np.loadtxt(path)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.shape[1] < 5:
        raise ValueError(f"Expected at least 5 VPLanet columns, got {arr.shape[1]}")
    return [
        InteriorState(
            age_yr=float(row[0]) * 1e9,
            mantle_temperature_k=float(row[1]),
            core_temperature_k=float(row[2]),
            radiogenic_power_w=float(row[3]) * 1e12,
            surface_heat_flux_w_m2=float(row[4]),
        )
        for row in arr
    ]
