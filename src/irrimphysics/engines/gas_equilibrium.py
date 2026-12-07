"""Finite elemental gas inventory to native thermochemical equilibrium."""
from __future__ import annotations

from math import fsum, isfinite, pi
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

from irrimphysics.constants import R_EARTH
from irrimphysics.physics.planet import planet_metrics
from irrimphysics.provenance import file_provenance


def feasible_mass_fractions(matrix, target, tolerance):
    """Find a nonnegative molecular seed satisfying the elemental mass fractions."""
    a, b = np.asarray(matrix, dtype=float), np.asarray(target, dtype=float)
    if (a.ndim != 2 or b.shape != (a.shape[0],) or not a.size
            or not np.isfinite(a).all() or not np.isfinite(b).all()
            or np.any(a < 0) or np.any(b < 0)
            or not np.allclose(a.sum(axis=0), 1, atol=1e-10, rtol=0)
            or not np.isclose(b.sum(), 1, atol=1e-10, rtol=0)
            or not isfinite(tolerance) or not 0 < tolerance < 1):
        raise ValueError("Invalid elemental mass-fraction constraints")
    # Exclude molecules containing explicitly absent elements; LP cannot
    # silently manufacture even tiny quantities of a missing element.
    allowed = ~np.any(a[b == 0] > 0, axis=0)
    if not np.any(allowed):
        raise ValueError("No species can represent the elemental inventory")
    active = b > 0
    # Scale each positive constraint by its target so trace elements
    # cannot be silently dropped by an absolute solver tolerance.
    scaled = a[active][:, allowed] / b[active, None]
    result = linprog(np.zeros(allowed.sum()), A_eq=scaled,
                     b_eq=np.ones(active.sum()), bounds=(0, None), method="highs")
    if not result.success:
        raise ValueError("Element inventory cannot be represented by the selected species: " + result.message)
    y = np.zeros(a.shape[1])
    y[allowed] = result.x
    if (np.any(y < 0) or not np.isfinite(y).all()
            or not np.isclose(y.sum(), 1, atol=tolerance, rtol=0)
            or np.any(np.abs(a[active] @ y - b[active]) > tolerance*b[active])):
        raise ValueError("Molecular seed does not conserve the elemental inventory")
    return y


def equilibrate_inventory(cfg, state: dict, mechanism: Path, output: Path) -> dict:
    import cantera as ct

    inventory = {e: float(v) for e, v in state["element_kg"].items()}
    temperature = float(state["temperature_k"])
    tolerance = float(state["element_relative_tolerance"])
    if (not inventory or any(not isfinite(v) or v < 0 for v in inventory.values())
            or not isfinite(temperature) or temperature <= 0
            or not isfinite(tolerance) or not 0 < tolerance < 1
            or not state["source"].strip()):
        raise ValueError("Require physical elemental inventory, temperature, tolerance and source")
    mass = fsum(inventory.values())
    if mass <= 0:
        raise ValueError("Require a positive atmospheric mass")
    reference = file_provenance(mechanism)
    parent = ct.Solution(str(mechanism.resolve()), state["phase"])
    if parent.thermo_model != "ideal-gas":
        raise ValueError("Require an ideal-gas native thermodynamic phase")
    names = state["species"]
    if not names or len(set(names)) != len(names) or not set(names).issubset(parent.species_names):
        raise ValueError("Specify distinct species from the supplied native phase")
    species = [parent.species(name) for name in names]
    if any(s.charge != 0 for s in species):
        raise ValueError("This neutral gas model does not support ions")
    gas = ct.Solution(thermo="ideal-gas", species=species)
    elements = gas.element_names
    if set(elements) != set(inventory):
        raise ValueError("Explicitly inventory every element in the selected species set")
    if not gas.min_temp <= temperature <= gas.max_temp:
        raise ValueError("Temperature outside selected native thermochemical data domain")
    matrix = np.array([[gas.n_atoms(s, e)*gas.atomic_weight(e)/gas.molecular_weights[j]
                        for j,s in enumerate(names)] for e in elements])
    target = np.array([inventory[e]/mass for e in elements])
    seed = feasible_mass_fractions(matrix, target, tolerance)
    gravity = planet_metrics(cfg).gravity_m_s2
    area = 4*pi*(cfg.planet.radius_earth*R_EARTH)**2
    pressure = mass*gravity/area
    gas.TPY = temperature, pressure, seed
    gas.equilibrate("TP", solver=state["solver"], rtol=float(state["solver_rtol"]),
                    max_steps=int(state["max_steps"]))
    actual = {e: float(gas.elemental_mass_fraction(e))*mass for e in elements}
    residual = {e: actual[e]-inventory[e] for e in elements}
    if any(not isfinite(actual[e]) or abs(residual[e]) > tolerance*inventory[e] for e in elements):
        raise ValueError("Native equilibrium did not conserve elemental mass")
    vmr = dict(zip(gas.species_names, map(float,gas.X),strict=True))
    if any(not isfinite(v) or v < 0 for v in vmr.values()) or not np.isclose(sum(vmr.values()),1,atol=1e-10,rtol=0):
        raise ValueError("Invalid native equilibrium gas composition")
    if file_provenance(mechanism) != reference:
        raise ValueError("Thermochemical mechanism changed during evaluation")
    output.mkdir(parents=True, exist_ok=False)
    snapshot = output / "equilibrium.yaml"
    gas.write_yaml(str(snapshot))
    return {"scenario": cfg.name, "state": state, "engine_version": ct.__version__,
            "mechanism": reference, "native_phase_snapshot": file_provenance(snapshot),
            "atmospheric_mass_kg": mass, "pressure_pa": pressure,
            "temperature_k": temperature, "vmr": vmr,
            "partial_pressure_pa": {s: pressure*x for s,x in vmr.items()},
            "species_kg": dict(zip(gas.species_names, (gas.Y*mass).tolist(), strict=True)),
            "mean_molar_mass_kg_mol": float(gas.mean_molecular_weight)/1000,
            "element_kg": actual, "element_residual_kg": residual,
            "limitations": ["Neutral ideal gas, fixed temperature and pressure; no condensation or dissolved species.",
                            "Constant-gravity thin-column pressure; uniform equilibrium composition is a candidate boundary.",
                            "Thermodynamic equilibrium is not a photochemical or kinetic steady state.",
                            "Selected native species and thermochemistry define the allowed phase; calibrate before climate use."]}
