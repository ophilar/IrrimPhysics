"""Conservative elemental transfer ledger for prescribed planetary evolution."""
from __future__ import annotations

from math import fsum, isclose, isfinite

from irrimphysics.constants import YEAR_S


def evolve_reservoirs(problem: dict) -> dict:
    """Integrate simultaneous constant transfer rates over explicit intervals.

    All masses are kg and rates kg/s. Space is an absorbing accounting
    reservoir. Exhaustion requires the caller to refine its physical rates;
    the ledger never clips, redistributes, or silently manufactures mass.
    """
    age = float(problem["initial_age_yr"])
    initial = problem["initial_kg"]
    if not isfinite(age) or age < 0 or not {"atmosphere", "space"}.issubset(initial):
        raise ValueError("Require an initial age, atmosphere and space reservoirs")
    elements = set(initial["atmosphere"])
    if not elements:
        raise ValueError("Specify elemental inventories")
    masses = {}
    for reservoir, inventory in initial.items():
        if set(inventory) != elements:
            raise ValueError("Every reservoir must explicitly specify every tracked element")
        masses[reservoir] = {e: float(v) for e, v in inventory.items()}
        if any(not isfinite(v) or v < 0 for v in masses[reservoir].values()):
            raise ValueError("Invalid initial inventory")
    totals = {e: fsum(m[e] for m in masses.values()) for e in elements}
    history = [{"age_yr": age, "inventory_kg": masses,
                "closure_kg": dict.fromkeys(sorted(elements), 0.0)}]
    if not problem["intervals"]:
        raise ValueError("Specify at least one transfer interval")
    for interval in problem["intervals"]:
        end = float(interval["end_age_yr"])
        if not isfinite(end) or end <= age:
            raise ValueError("Interval ends must strictly increase")
        dt = (end - age) * YEAR_S
        changes = {r: {e: [] for e in sorted(elements)} for r in masses}
        transfers = []
        for transfer in interval["transfers"]:
            origin, destination = transfer["from"], transfer["to"]
            element = transfer["element"]
            rate = float(transfer["rate_kg_s"])
            if (origin not in masses or destination not in masses or origin == destination
                    or origin == "space" or element not in elements
                    or not isinstance(transfer["source"], str) or not transfer["source"].strip()
                    or not isfinite(rate) or rate < 0):
                raise ValueError("Invalid elemental transfer")
            amount = rate * dt
            if not isfinite(amount):
                raise ValueError("Nonfinite integrated transfer")
            changes[origin][element].append(-amount)
            changes[destination][element].append(amount)
            transfers.append({**transfer, "transferred_kg": amount})
        updated = {r: {e: fsum([mass, *changes[r][e]]) for e, mass in inventory.items()}
                   for r, inventory in masses.items()}
        for reservoir, inventory in updated.items():
            for e, mass in inventory.items():
                if not isfinite(mass) or mass < 0:
                    raise ValueError(f"Inventory exhausted: {reservoir}/{e} at {end} yr")
        closure = {e: fsum(m[e] for m in updated.values()) - totals[e] for e in sorted(elements)}
        if any(not isclose(fsum(m[e] for m in updated.values()), totals[e],
                           rel_tol=1e-12, abs_tol=0) for e in elements):
            raise ArithmeticError("Elemental inventory does not close")
        history.append({"age_yr": end, "inventory_kg": updated,
                        "transfers": transfers, "closure_kg": closure})
        masses = updated
        age = end
    return {"initial_element_totals_kg": totals, "history": history,
            "limitations": ["Prescribed simultaneous piecewise-constant fluxes, not a coupled physical rate solver.",
                            "All transfers require an identified source; source descriptions alone do not qualify rates.",
                            "Elemental masses do not determine molecular speciation or partial pressures.",
                            "The caller must update physical rates before depletion; no automatic supply or replenishment."]}
