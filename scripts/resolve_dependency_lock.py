"""Generate a candidate wheel lock; commit only after review and vulnerability audit."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def resolve(profile: str, destination: Path, local_wheel: Path | None = None, *, amuse_source: Path | None = None) -> None:
    manifest = tomllib.loads((ROOT / "pyproject.toml").read_text())
    project = manifest["project"]
    extras = project["optional-dependencies"]
    requirements = [*project["dependencies"], *extras["dev"]]
    if profile == "native":
        for name in ("visualization", "water", "carbonate", "thermochemistry", "rebound"):
            requirements.extend(r for r in extras[name] if not r.startswith("reboundx=="))
        requirements.extend(manifest["build-system"]["requires"])
        # Runtime dependencies declared by the recorded VPLanet and ExoPlaSim sources.
        requirements.extend(["setuptools==84.2.1", "wheel==0.48.0", "ninja", "meson",
                             "vplot>=1.0.5", "vspace>=2.3.2", "bigplanet>=3.0.1",
                             "multiplanet>=2.0.3", "astropy>=3.0", "tqdm", "seaborn"])
    elif profile == "amuse":
        if amuse_source is None:
            raise ValueError("AMUSE resolution requires the reviewed source checkout")
        from check_dependency_locks import read_lock
        # Preserve the already reviewed base closure, not just its direct pins.
        requirements = [f"{name}=={pin[0]}" for name,pin in
                        read_lock(ROOT / "locks/base-3.12.txt").items()]
        framework = tomllib.loads((amuse_source / "src/pyproject.toml").read_text())
        hermite = tomllib.loads((amuse_source / "src/amuse_hermite/packages/amuse-hermite/pyproject.toml").read_text())
        requirements.extend(framework["project"]["dependencies"])
        requirements.extend(r for r in hermite["project"]["dependencies"]
                            if r != "amuse-framework")
        requirements.extend(framework["build-system"]["requires"])
        requirements.extend(hermite["build-system"]["requires"])
        requirements.extend(manifest["build-system"]["requires"])
        requirements.append("wheel==0.48.0")
    elif profile == "amuse":
        # Runtime and build requirements of pinned AMUSE v2026.3.0
        # src/pyproject.toml and Hermite package metadata. Resolve only
        # third-party wheels; the reviewed AMUSE source is built separately.
        requirements.extend(["docutils>=0.6", "mpi4py>=1.1.0", "h5py>=1.1.0",
                             "hatchling==1.33.0", "versioningit", "wheel==0.48.0"])
    elif profile == "rebound":
        requirements.extend(r for r in extras[profile] if not r.startswith("reboundx=="))
        requirements.extend(["setuptools==84.2.1", "wheel==0.48.0"])
    elif profile != "base":
        requirements.extend(extras[profile])
    if profile == "native":
        if local_wheel is None or not local_wheel.is_file():
            raise ValueError("Native resolution requires the recorded VPLanet wheel")
        requirements.append(str(local_wheel.resolve()))
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.json"
        subprocess.run([sys.executable, "-m", "pip", "--isolated", "install",
                        "--dry-run", "--ignore-installed", "--only-binary=:all:",
                        "--index-url", "https://pypi.org/simple", "--report",
                        str(report), *requirements], check=True, timeout=600)
        data = json.loads(report.read_text())
    pins = []
    for item in data["install"]:
        metadata = item["metadata"]
        download = item["download_info"]
        url = urlparse(download["url"])
        if local_wheel is not None and metadata["name"].lower() == "vplanet" and url.scheme == "file":
            continue
        digest = download["archive_info"]["hashes"]["sha256"]
        if (url.scheme != "https" or url.hostname != "files.pythonhosted.org"
                or not url.path.endswith(".whl")
                or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("Expected a hash-identified PyPI wheel")
        pins.append(f'{metadata["name"]}=={metadata["version"]} --hash=sha256:{digest}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("# Candidate lock; Linux x86_64, CPython 3.12.\n"
                           + "\n".join(sorted(pins, key=str.lower)) + "\n")


if __name__ == "__main__":
    profile = sys.argv[1]
    source = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    if profile == "amuse":
        resolve(profile, Path(sys.argv[2]), amuse_source=source)
    else:
        resolve(profile, Path(sys.argv[2]), source)
