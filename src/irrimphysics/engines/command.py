from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import math
import shutil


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


def run_command(command: list[str], cwd: Path, *, timeout: float = 14400,
                capture_output: bool = True) -> CommandResult:
    """Run a trusted operator-selected engine without a shell or unbounded wait."""
    if not command or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("A command and a finite positive timeout are required")
    executable = shutil.which(command[0])
    if executable is None:
        raise FileNotFoundError(f"Engine executable not found: {command[0]}")
    actual = Path(executable).absolute()  # Keep virtual-environment interpreter symlinks intact.
    if actual.suffix.lower() in {".bat", ".cmd"}:
        raise ValueError("Windows shell scripts are not native engine executables")
    command = [str(actual), *command[1:]]
    p = subprocess.run(command, cwd=cwd, capture_output=capture_output, text=True,
                       timeout=timeout, shell=False)
    return CommandResult(
        command=tuple(command),
        cwd=cwd,
        returncode=p.returncode,
        stdout=p.stdout or "",
        stderr=p.stderr or "",
    )
