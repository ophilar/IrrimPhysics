from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar

from irrimphysics.provenance import verify_vendor_checkout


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


@lru_cache(maxsize=4)
def _load_callable(rows_root: Path, revision: str):
    if verify_vendor_checkout(rows_root, "rows") != revision:
        raise ValueError("ROWS revision changed during loading")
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


def evaluate_rows(
    rows_root: str | Path,
    *,
    mass_earth: float,
    total_iron_weight_fraction_percent: float,
    water_mass_fraction: float,
) -> tuple[RowsResult, dict[str, np.ndarray]]:
    root = Path(rows_root).resolve()
    revision = verify_vendor_checkout(root, "rows")
    function = _load_callable(root, revision)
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
    summary = RowsResult(
        radius_earth=float(radius_earth),
        core_radius_earth=float(core_radius_earth),
        rocky_radius_earth=float(rocky_radius_earth),
        moment_of_inertia_factor=float(moi),
        surface_gravity_m_s2=float(np.asarray(gravity)[-1]),
        central_pressure_gpa=float(np.asarray(pressure)[0] / 1e9),
        has_high_pressure_ice=high_pressure_ice,
    )
    return summary, {
        "radius_m": np.asarray(radius),
        "pressure_pa": np.asarray(pressure),
        "temperature_k": np.asarray(temperature),
        "material_id": material,
    }


def run_rows(
    rows_root: str | Path,
    *,
    mass_earth: float,
    total_iron_weight_fraction_percent: float,
    water_mass_fraction: float,
) -> RowsResult:
    summary, _ = evaluate_rows(
        rows_root, mass_earth=mass_earth,
        total_iron_weight_fraction_percent=total_iron_weight_fraction_percent,
        water_mass_fraction=water_mass_fraction,
    )
    return summary


@dataclass(frozen=True)
class RowsRadiusFit:
    total_iron_weight_fraction_percent: float
    target_radius_earth: float
    model_radius_earth: float
    absolute_radius_error_earth: float
    result: RowsResult


def fit_iron_fraction_for_radius(
    rows_root: str | Path,
    *,
    mass_earth: float,
    target_radius_earth: float,
    water_mass_fraction: float,
    iron_bounds_percent: tuple[float, float] = (5.0, 70.0),
) -> RowsRadiusFit:
    cache: dict[float, RowsResult] = {}

    def evaluate(iron: float) -> RowsResult:
        key = round(float(iron), 10)
        if key not in cache:
            cache[key] = run_rows(
                rows_root,
                mass_earth=mass_earth,
                total_iron_weight_fraction_percent=float(iron),
                water_mass_fraction=water_mass_fraction,
            )
        return cache[key]

    def objective(iron: float) -> float:
        r = evaluate(iron).radius_earth
        return (r - target_radius_earth) ** 2

    opt = minimize_scalar(
        objective,
        bounds=iron_bounds_percent,
        method="bounded",
        options={"xatol": 1e-3},
    )
    result = evaluate(float(opt.x))
    return RowsRadiusFit(
        total_iron_weight_fraction_percent=float(opt.x),
        target_radius_earth=target_radius_earth,
        model_radius_earth=result.radius_earth,
        absolute_radius_error_earth=abs(result.radius_earth - target_radius_earth),
        result=result,
    )
