from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class RowsResult:
    radius_earth: float
    core_radius_earth: float
    rocky_radius_earth: float
    moment_of_inertia_factor: float
    surface_gravity_m_s2: float
    central_pressure_gpa: float
    has_high_pressure_ice: bool


@contextmanager
def _cwd(path: Path):
    old = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


def _load_callable(rows_root: Path):
    notebook = rows_root / "Interior_Structure.ipynb"
    obj = json.loads(notebook.read_text(encoding="utf-8"))
    code_cells = [
        "".join(cell.get("source", []))
        for cell in obj.get("cells", [])
        if cell.get("cell_type") == "code"
    ]
    if len(code_cells) < 3:
        raise RuntimeError("Unexpected ROWS notebook layout")

    namespace: dict = {}
    sys.path.insert(0, str(rows_root))
    try:
        with _cwd(rows_root):
            exec(code_cells[0], namespace)
            exec(code_cells[1], namespace)
            function_cell = next(
                cell for cell in code_cells if cell.lstrip().startswith("def interior_structure")
            )
            exec(function_cell, namespace)
    finally:
        try:
            sys.path.remove(str(rows_root))
        except ValueError:
            pass

    return namespace["interior_structure"]


def run_rows(
    rows_root: str | Path,
    *,
    mass_earth: float,
    total_iron_weight_fraction_percent: float,
    water_mass_fraction: float,
) -> RowsResult:
    root = Path(rows_root).resolve()
    function = _load_callable(root)
    with _cwd(root):
        result = function(
            mass_earth,
            total_iron_weight_fraction_percent,
            water_mass_fraction * 100.0,
        )

    (
        radius_earth,
        core_radius_earth,
        rocky_radius_earth,
        moi,
        radius,
        density,
        gravity,
        pressure,
        temperature,
        alpha,
        cp,
        mass,
        elcond,
        vp,
        vs,
        kt,
        ks,
        mu,
        material,
        gamma,
        tm_sol,
    ) = result

    material = np.asarray(material)
    # ROWS uses negative material IDs for ice phases and zero for liquid water.
    high_pressure_ice = bool(np.any(material <= -3))
    return RowsResult(
        radius_earth=float(radius_earth),
        core_radius_earth=float(core_radius_earth),
        rocky_radius_earth=float(rocky_radius_earth),
        moment_of_inertia_factor=float(moi),
        surface_gravity_m_s2=float(np.asarray(gravity)[-1]),
        central_pressure_gpa=float(np.asarray(pressure)[0] / 1e9),
        has_high_pressure_ice=high_pressure_ice,
    )
