"""Validate molecular gas amounts against independent elemental phase totals."""
from math import fsum, isfinite
import re


def gas_mixture(gas_mol, element_balance, *, relative, absolute_mol):
    if (not gas_mol or not element_balance or not isfinite(relative)
            or not 0 < relative < 1 or not isfinite(absolute_mol) or absolute_mol < 0):
        raise ValueError("Invalid gas inventory or tolerance")
    totals = {e: [] for e in element_balance}
    amounts = {}
    for phase, amount in gas_mol.items():
        if not re.fullmatch(r"(?:[A-Z][a-z]?\d*)+\(g\)", phase):
            raise ValueError("Require native neutral gas names with explicit molecular formulas")
        amount = float(amount)
        if not isfinite(amount) or amount < 0:
            raise ValueError("Invalid gas mole amount")
        formula = phase[:-3]
        amounts[formula] = amount
        for element, count in re.findall(r"([A-Z][a-z]?)(\d*)", formula):
            n = int(count or "1")
            if n <= 0 or element not in totals:
                raise ValueError("Molecular formula outside the tracked elemental basis")
            totals[element].append(n*amount)
    residuals = {}
    for element, terms in totals.items():
        target = float(element_balance[element]["phase_mol"]["gas"])
        if not isfinite(target) or target < 0:
            raise ValueError("Invalid native elemental gas amount")
        residual = fsum(terms)-target
        if abs(residual) > max(relative*target, absolute_mol):
            raise ValueError(f"Molecular gas inventory does not close for {element}")
        residuals[element] = residual
    total = fsum(amounts.values())
    if not isfinite(total) or total <= 0:
        raise ValueError("No surviving gas")
    return {"vmr": {k:v/total for k,v in amounts.items()}, "gas_element_residual_mol": residuals}
