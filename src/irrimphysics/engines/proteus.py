"""Run and inspect the upstream PROTEUS CHILI Earth reference case."""

from __future__ import annotations

import csv
import hashlib
import math
import os
from pathlib import Path
import subprocess
import tomllib

from irrimphysics.io import write_json
from irrimphysics.provenance import executable_provenance


def inspect_earth_result(directory: Path, *, melt_threshold: float) -> dict:
    """Check output integrity and the upstream solidification termination criterion."""
    if not math.isfinite(melt_threshold) or not 0 < melt_threshold < 1:
        raise ValueError("Expected a melt threshold between zero and one")
    status = (directory / "status").read_text(encoding="utf-8").strip()
    status_code = int(status.split()[0])
    fields = ("Time", "Phi_global", "M_planet", "R_int", "T_magma", "P_surf")
    first_time = None
    previous_time = None
    final = None
    count = 0
    with (directory / "runtime_helpfile.csv").open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        for row in reader:
            values = {key: float(row[key]) for key in fields}
            if not all(math.isfinite(value) for value in values.values()):
                raise ValueError("Non-finite PROTEUS reference output")
            time = values["Time"]
            if (
                time < 0 or (previous_time is not None and time < previous_time)
                or not 0 <= values["Phi_global"] <= 1
                or min(values["M_planet"], values["R_int"], values["T_magma"]) <= 0
                or values["P_surf"] < 0
            ):
                raise ValueError("Invalid physical reference history")
            if first_time is None:
                first_time = time
            previous_time = time
            final = values
            count += 1
    if final is None or count < 2 or final["Time"] <= first_time:
        raise ValueError("PROTEUS reference did not advance simulation time")
    return {
        "status": status,
        "status_code": status_code,
        "rows": count,
        "final": final,
        "melt_threshold": melt_threshold,
        "solidification_criterion_met": (
            status_code == 10 and final["Phi_global"] <= melt_threshold
        ),
    }


def run_earth_reference(
    checkout: Path,
    executable: Path,
    output_root: Path,
    *,
    offline: bool = False,
) -> dict:
    """Use the installed upstream scientific stack; never modify its inputs."""
    checkout = checkout.resolve(strict=True)
    config = checkout / "input" / "chili" / "intercomp" / "earth.toml"
    config_bytes = config.read_bytes()
    settings = tomllib.loads(config_bytes.decode("utf-8"))
    expected_modules = {
        "star": "mors", "interior_struct": "zalmoxis",
        "interior_energetics": "aragog", "outgas": "calliope",
        "atmos_clim": "agni", "escape": "zephyrus",
    }
    for section, module in expected_modules.items():
        if settings[section]["module"] != module:
            raise ValueError(f"Reference config changed: expected {section}={module}")
    run_name = settings["params"]["out"]["path"]
    if Path(run_name).name != run_name or run_name in ("", ".", "..", "auto"):
        raise ValueError("Reference must have a fixed, single-directory output name")
    threshold = settings["params"]["stop"]["solid"]["phi_crit"]
    provenance = executable_provenance(executable)
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=checkout, text=True
    ).strip()
    if subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=checkout, text=True,
    ).strip():
        raise ValueError("PROTEUS tracked checkout must be clean for reference qualification")
    output_root = output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=False)
    manifest = {
        "case": "CHILI Earth",
        "proteus_commit": commit,
        "config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "executable": provenance,
        "modules": expected_modules,
        "offline": offline,
    }
    write_json(output_root / "reference_manifest.json", manifest)
    command = [provenance["path"], "start", "-c", str(config)]
    if offline:
        command.append("--offline")
    subprocess.run(
        command, cwd=checkout, check=True,
        env={**os.environ, "PROTEUS_OUTPUT_PATH": str(output_root)},
    )
    result = {
        **manifest,
        **inspect_earth_result(output_root / run_name, melt_threshold=threshold),
        "limitations": [
            "Termination and physical output checks are not independent scientific validation.",
            "Reference comparison and energy/element conservation remain required.",
            "External engine dependency revisions must be archived before scientific promotion.",
        ],
    }
    write_json(output_root / "reference_summary.json", result)
    if not result["solidification_criterion_met"]:
        raise RuntimeError("PROTEUS Earth reference did not meet solidification criterion")
    return result
