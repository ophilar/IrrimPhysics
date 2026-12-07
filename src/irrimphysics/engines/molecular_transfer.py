"""Expand explicit molecular gas transfers into elemental rates and parcel moles."""
from math import fsum, isfinite
import re


def gas_transfers(events, gas_mol, *, participating, inventory, masses, copies, seconds):
    if not all(isfinite(v) and v > 0 for v in (copies, seconds)):
        raise ValueError("Invalid parcel scaling or interval duration")
    if set(masses) != set(inventory["atmosphere"]) or any(
        not isfinite(v) or v <= 0 for v in masses.values()
    ):
        raise ValueError("Invalid elemental molar masses")
    if any(not isfinite(v) or v < 0 for v in gas_mol.values()):
        raise ValueError("Invalid native gas amounts")
    changes = {g: [] for g in gas_mol}
    transfers = []
    for event in events:
        origin, destination, gas = (event[k] for k in ("from", "to", "phase"))
        rate = float(event["mol_s"])
        source = event["source"]
        if (origin not in inventory or destination not in inventory or origin == "space"
                or (origin == "atmosphere") == (destination == "atmosphere")
                or (destination if origin == "atmosphere" else origin) in participating
                or gas not in changes or not re.fullmatch(r"(?:[A-Z][a-z]?\d*)+\(g\)", gas)
                or not isfinite(rate) or rate < 0 or not isinstance(source, str) or not source.strip()):
            raise ValueError("Invalid or unsupported molecular transfer")
        changes[gas].append(rate * seconds / copies * (1 if destination == "atmosphere" else -1))
        counts = {}
        for element, count in re.findall(r"([A-Z][a-z]?)(\d*)", gas[:-3]):
            n = int(count or "1")
            if element not in masses or n <= 0:
                raise ValueError("Molecule outside elemental basis")
            counts[element] = counts.get(element, 0) + n
        for element, n in counts.items():
            transfers.append({"from": origin, "to": destination, "element": element,
                              "rate_kg_s": rate*n*masses[element], "source": source})
    updated = {g: fsum([v, *changes[g]]) for g, v in gas_mol.items()}
    if any(not isfinite(v) or v < 0 for v in updated.values()) or fsum(updated.values()) <= 0:
        raise ValueError("Molecular gas inventory exhausted")
    return transfers, updated
