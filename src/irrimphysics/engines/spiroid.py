from __future__ import annotations

from pathlib import Path
import shutil

from .command import CommandResult, run_command


class SpiroidEngine:
    """Thin process adapter. Contains no story logic."""

    def __init__(self, executable: str | Path | None = None):
        if executable is None:
            executable = shutil.which("spiroid") or "spiroid"
        self.executable = str(executable)

    def run(self, config: str | Path, output_dir: str | Path) -> CommandResult:
        config = Path(config).resolve()
        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        return run_command(
            [self.executable, str(config), str(output_dir)],
            cwd=config.parent,
        ).check()
