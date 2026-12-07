"""Verify committed direct dependency and wheel-lock consistency."""
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]
LOCKS = ROOT / "locks"
PIN = re.compile(r"([A-Za-z0-9_.-]+)==([^\s]+) --hash=sha256:([a-f0-9]{64})")


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def read_lock(path, active=()):
    path = path.resolve(strict=True)
    if path.parent != LOCKS or path in active:
        raise ValueError(f"Invalid or cyclic lock include: {path}")
    result = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-r "):
            entries = read_lock(path.parent / line[3:], (*active, path))
        else:
            match = PIN.fullmatch(line)
            if match is None:
                raise ValueError(f"Invalid hash lock entry: {path}: {line}")
            entries = {normalize(match[1]): (match[2], match[3])}
        for name, pin in entries.items():
            if name in result and result[name] != pin:
                raise ValueError(f"Inconsistent locked package: {name}")
            result[name] = pin
    return result


def check():
    manifest = tomllib.loads((ROOT / "pyproject.toml").read_text())
    project = manifest["project"]
    extras = project["optional-dependencies"]
    for profile in ("base", "visualization", "water", "carbonate", "thermochemistry", "rebound", "native"):
        lock = read_lock(LOCKS / f"{profile}-3.12.txt")
        requirements = [*project["dependencies"], *extras["dev"]]
        if profile == "native":
            for extra in ("visualization", "water", "carbonate", "thermochemistry", "rebound"):
                requirements.extend(extras[extra])
            requirements.extend(manifest["build-system"]["requires"])
        elif profile != "base":
            requirements.extend(extras[profile])
        if profile in ("rebound", "native"):
            lock.update(read_lock(LOCKS / "reboundx-source.txt"))
        for requirement in requirements:
            name, version = requirement.split("==")
            if lock.get(normalize(name), (None,))[0] != version:
                raise ValueError(f"{profile}: lock drift for {requirement}")
    print("All seven dependency profiles agree with direct pins.")


if __name__ == "__main__":
    check()
