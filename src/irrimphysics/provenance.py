from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path


def _git(args: list[str], cwd: Path) -> str | None:
    try:
        return subprocess.check_output(
            ["git", *args], cwd=cwd, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _checkout_commit(path: Path) -> str | None:
    """Reject uninitialized submodule directories and Git parent discovery."""
    if not path.is_dir():
        return None
    top_level = _git(["rev-parse", "--show-toplevel"], path)
    if not top_level or Path(top_level).resolve() != path.resolve():
        return None
    return _git(["rev-parse", "HEAD"], path)


def executable_provenance(executable: Path) -> dict[str, str]:
    """Fingerprint the artifact selected for launch, not its vendor checkout."""
    actual = executable.resolve(strict=True)
    with actual.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(actual), "sha256": digest}


def engine_provenance(repo_root: str | Path) -> dict[str, str | None]:
    root = Path(repo_root)
    result: dict[str, str | None] = {
        "irrimphysics_commit": _checkout_commit(root),
    }
    for name in ["vplanet", "spiroid", "exoplasim", "agni", "socrates", "rows"]:
        p = root / "vendor" / name
        result[f"{name}_commit"] = _checkout_commit(p)
    return result
