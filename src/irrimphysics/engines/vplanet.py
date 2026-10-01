from __future__ import annotations

from pathlib import Path
import shutil

from .command import CommandResult, run_command


class VPlanetEngine:
    """Thin process adapter. Contains no story logic."""

    def __init__(self, executable: str | Path | None = None):
        if executable is None:
            executable = shutil.which("vplanet") or "vplanet"
        self.executable = str(executable)

    def run(self, input_file: str | Path) -> CommandResult:
        input_file = Path(input_file).resolve()
        return run_command(
            [self.executable, input_file.name],
            cwd=input_file.parent,
        ).check()
