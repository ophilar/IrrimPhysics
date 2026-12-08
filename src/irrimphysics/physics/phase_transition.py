"""Conservative acceptance gate for a native equilibrium redistribution."""
from math import isfinite
from irrimphysics.physics.reservoirs import relative_inventory_residual


def accept_equilibrium(inventory, candidate, totals, *, participating):
    """Keep the original elemental authority, including nonparticipating stocks."""
    if (set(inventory) != set(candidate) or "space" not in inventory
            or "space" in participating or not participating.issubset(inventory)):
        raise ValueError("Invalid equilibrium reservoir scope")
    if not totals or any(not isfinite(v) or v < 0 for v in totals.values()):
        raise ValueError("Invalid authoritative elemental totals")
    for r in inventory:
        for stocks in (inventory[r], candidate[r]):
            if set(stocks) != set(totals) or any(not isfinite(v) or v < 0 for v in stocks.values()):
                raise ValueError("Invalid elemental inventory")
        if r not in participating and inventory[r] != candidate[r]:
            raise ValueError(f"Equilibrium changed nonparticipating reservoir: {r}")
    closure = {}
    for e, total in totals.items():
        _,before_ok=relative_inventory_residual((m[e] for m in inventory.values()),(total,),relative=1e-12)
        residual,after_ok=relative_inventory_residual((m[e] for m in candidate.values()),(total,),relative=1e-12)
        if not (before_ok and after_ok):
            raise ValueError(f"Equilibrium violates authoritative elemental balance: {e}")
        closure[e]=float(residual)
    return {"inventory_kg": {r: dict(m) for r, m in candidate.items()},
            "closure_kg": closure,
            "redistribution_kg": {r: {e: candidate[r][e]-inventory[r][e] for e in totals}
                                  for r in sorted(participating)}}
