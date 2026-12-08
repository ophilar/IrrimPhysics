"""Conservative elemental transfer ledger for prescribed planetary evolution."""
from __future__ import annotations

from math import isfinite
from fractions import Fraction

from irrimphysics.constants import YEAR_S


def inventory_residual(actual,expected):
    """Exact difference of represented inventory terms, before report rounding."""
    return sum(map(Fraction,actual))-sum(map(Fraction,expected))


def relative_inventory_residual(actual,expected,*,relative):
    """Exact residual with the symmetric relative tolerance of math.isclose.

    Both inventories have already passed caller-owned finite/nonnegative checks.
    """
    a=sum(map(Fraction,actual))
    b=sum(map(Fraction,expected))
    residual=a-b
    return residual,abs(residual)<=Fraction(relative)*max(a,b)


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
    # Keep exact dyadic state for the represented inputs across epochs.
    # Public output remains binary64; do not feed rounded reports back
    # into the internal ledger.
    masses = {}
    def snapshot(state):
        return {r:{e:float(mass) for e,mass in inventory.items()}
                for r,inventory in state.items()}
    for reservoir, inventory in initial.items():
        if set(inventory) != elements:
            raise ValueError("Every reservoir must explicitly specify every tracked element")
        represented={e:float(v) for e,v in inventory.items()}
        if any(not isfinite(v) or v<0 for v in represented.values()):
            raise ValueError("Invalid initial inventory")
        masses[reservoir]={e:Fraction(v) for e,v in represented.items()}
    totals={e:sum(m[e] for m in masses.values()) for e in elements}
    history = [{"age_yr": age, "inventory_kg": snapshot(masses),
                "closure_kg": dict.fromkeys(sorted(elements), 0.0)}]
    if not problem["intervals"]:
        raise ValueError("Specify at least one transfer interval")
    for interval in problem["intervals"]:
        end = float(interval["end_age_yr"])
        if not isfinite(end) or end <= age:
            raise ValueError("Interval ends must strictly increase")
        dt=(Fraction(end)-Fraction(age))*Fraction(YEAR_S)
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
            amount=Fraction(rate)*dt
            if not isfinite(float(amount)):
                raise ValueError("Nonfinite integrated transfer")
            changes[origin][element].append(-amount)
            changes[destination][element].append(amount)
            transfers.append({**transfer, "transferred_kg": float(amount)})
        updated = {r: {e: mass+sum(changes[r][e]) for e, mass in inventory.items()}
                   for r, inventory in masses.items()}
        for reservoir, inventory in updated.items():
            for e, mass in inventory.items():
                if mass < 0:
                    raise ValueError(f"Inventory exhausted: {reservoir}/{e} at {end} yr")
        closure={e:inventory_residual((m[e] for m in updated.values()),(totals[e],)) for e in sorted(elements)}
        if any(closure.values()):
            raise ArithmeticError("Elemental inventory does not close")
        rounded=snapshot(updated)
        rounded_closure={e:float(inventory_residual((m[e] for m in rounded.values()),(totals[e],)))
                         for e in sorted(elements)}
        history.append({"age_yr": end, "inventory_kg": rounded,
                        "transfers": transfers, "closure_kg": {e:float(v) for e,v in closure.items()},
                        "rounded_inventory_residual_kg":rounded_closure})
        masses = updated
        age = end
    return {"initial_element_totals_kg": {e:float(v) for e,v in totals.items()}, "history": history,
            "limitations": ["Prescribed simultaneous piecewise-constant fluxes, not a coupled physical rate solver.",
                            "Exact accounting of represented binary64 inputs; report masses are rounded independently.",
                            "All transfers require an identified source; source descriptions alone do not qualify rates.",
                            "Elemental masses do not determine molecular speciation or partial pressures.",
                            "The caller must update physical rates before depletion; no automatic supply or replenishment."]}
