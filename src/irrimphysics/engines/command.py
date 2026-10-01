from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess


@dataclass(frozen=True)
class CommandResult:
    command: tuple[str, ...]
    cwd: Path
    returncode: int
    stdout: str
    stderr: str

    def check(self) -> "CommandResult":
        if self.returncode != 0:
            raise RuntimeError(
                f"Engine failed ({self.returncode}): {' '.join(self.command)}\n"
                f"{self.stderr}"
            )
        return self


def run_command(command: list[str], cwd: Path) -> CommandResult:
    p = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    return CommandResult(
        command=tuple(command),
        cwd=cwd,
        returncode=p.returncode,
        stdout=p.stdout,
        stderr=p.stderr,
    )
