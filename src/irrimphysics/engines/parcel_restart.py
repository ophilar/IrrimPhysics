"""Native chemical checkpoint validation for a closed three-phase parcel."""
from __future__ import annotations

import re
from pathlib import Path

from irrimphysics.provenance import file_provenance

RAW = {"SOLUTION_RAW", "GAS_PHASE_RAW", "EQUILIBRIUM_PHASES_RAW"}
DISABLE = {"USE mix none", "USE reaction none", "USE reaction_temperature none",
           "USE reaction_pressure none"}


def restart_text(text: str) -> str:
    """Keep only the three saved raw entities and discard native USE resets."""
    seen = set()
    lines = []
    current = None
    for line in text.splitlines():
        clean = line.split("#",1)[0].strip()
        if not clean:
            continue
        if clean in DISABLE or clean == "END":
            current = None
            continue
        parts = clean.split()
        if parts[0] in RAW:
            if len(parts) < 2 or parts[1] != "1" or parts[0] in seen:
                raise ValueError("Require one native raw entity per phase with ID 1")
            current = parts[0]
            seen.add(current)
        elif (current is None or not line[0].isspace()
              or ";" in clean or '"' in clean or "$" in clean):
            raise ValueError("Unexpected native checkpoint content")
        elif re.match(r"^(?:DATABASE|INCLUDE|USE|END|RUN_CELLS|SAVE|DUMP|SOLUTION|GAS_PHASE|EQUILIBRIUM_PHASES)\b", clean, re.I):
            raise ValueError("Unexpected native checkpoint directive")
        lines.append(line)
    if seen != RAW:
        raise ValueError("Missing native raw entity")
    return "\n".join(lines)+"\n"


def load_checkpoint(evidence: dict, database: Path, executable: Path) -> str:
    path = Path(evidence["file"]["path"])
    if file_provenance(path) != evidence["file"]:
        raise ValueError("Native checkpoint changed")
    for key,p in (("database",database),("executable",executable)):
        if file_provenance(p)["sha256"] != evidence[key]["sha256"]:
            raise ValueError(f"Native checkpoint {key} differs")
    result = restart_text(path.read_text(encoding="utf-8"))
    if file_provenance(path) != evidence["file"]:
        raise ValueError("Native checkpoint changed during read")
    return result


def unchanged_parcel(before, after, participating):
    """Element masses cannot specify the chemistry of an external transfer."""
    if any(before[r] != after[r] for r in participating):
        raise ValueError("Changed parcel stocks require explicit chemical initialization")
