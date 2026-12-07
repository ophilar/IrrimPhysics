from __future__ import annotations

import hashlib
import platform
import subprocess
import shutil
import sys
from importlib.metadata import distributions
from pathlib import Path


def _git(args: list[str], cwd: Path) -> str | None:
    git = shutil.which("git")
    if git is None:
        return None
    try:
        return subprocess.check_output(
            [str(Path(git).resolve(strict=True)), *args], cwd=cwd, text=True, stderr=subprocess.DEVNULL, timeout=30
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


def file_provenance(path: Path) -> dict[str, str]:
    """Fingerprint the actual input or executable bytes."""
    actual = path.resolve(strict=True)
    with actual.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(actual), "sha256": digest}


# Existing public API; all file fingerprints share one implementation.
executable_provenance = file_provenance


def python_provenance() -> dict:
    """Snapshot installed distributions in the current interpreter."""
    return {
        "executable": sys.executable,
        "version": platform.python_version(),
        "distributions": dict(sorted(
            (dist.metadata["Name"], dist.version) for dist in distributions()
        )),
    }


def engine_provenance(repo_root: str | Path) -> dict[str, str | None]:
    root = Path(repo_root)
    result: dict[str, str | None] = {
        "irrimphysics_commit": _checkout_commit(root),
    }
    for name in ["vplanet", "spiroid", "exoplasim", "agni", "socrates", "rows"]:
        p = root / "vendor" / name
        result[f"{name}_commit"] = _checkout_commit(p)
    return result
