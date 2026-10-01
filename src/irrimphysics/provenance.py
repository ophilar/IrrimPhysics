from __future__ import annotations

import subprocess
from pathlib import Path


def _git(args: list[str], cwd: Path) -> str | None:
    try:
        return subprocess.check_output(
            ["git", *args], cwd=cwd, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return None


def engine_provenance(repo_root: str | Path) -> dict[str, str | None]:
    root = Path(repo_root)
    result: dict[str, str | None] = {
        "irrimphysics_commit": _git(["rev-parse", "HEAD"], root),
    }
    for name in ["vplanet", "spiroid", "exoplasim", "agni", "socrates", "rows"]:
        p = root / "vendor" / name
        result[f"{name}_commit"] = _git(["rev-parse", "HEAD"], p) if p.exists() else None
    return result
