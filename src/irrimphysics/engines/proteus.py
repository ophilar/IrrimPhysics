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


def read_helpfile(path: Path, fields):
    """Yield finite native PROTEUS helpfile rows for explicitly requested columns."""
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if not reader.fieldnames or not set(fields).issubset(reader.fieldnames):
            raise ValueError("PROTEUS helpfile missing required physical or ledger columns")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("PROTEUS helpfile contains duplicate columns")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Malformed PROTEUS helpfile row")
            values = {key: float(row[key]) for key in fields}
            if not all(math.isfinite(value) for value in values.values()):
                raise ValueError("Non-finite PROTEUS reference output")
            yield values


def inspect_earth_result(directory: Path, *, melt_threshold: float) -> dict:
    """Check output integrity and the upstream solidification termination criterion."""
    if not math.isfinite(melt_threshold) or not 0 < melt_threshold < 1:
        raise ValueError("Expected a melt threshold between zero and one")
    status = (directory / "status").read_text(encoding="utf-8").strip()
    status_code = int(status.split()[0])
    energy_fields = ("E_residual_cons_frac", "E_core_residual_frac", "solver_residual_J")
    inventory_fields = ("H_kg_total", "C_kg_total", "M_vol_initial", "esc_kg_cumulative", "M_desiccated")
    fields = ("Time", "Phi_global", "M_planet", "R_int", "T_magma", "P_surf",
              *energy_fields, *inventory_fields)
    energy_peaks = dict.fromkeys(energy_fields, 0.0)
    first = None
    previous_time = None
    final = None
    count = 0
    for values in read_helpfile(directory / "runtime_helpfile.csv", fields):
        time = values["Time"]
        if (
            time < 0 or (previous_time is not None and time < previous_time)
            or not 0 <= values["Phi_global"] <= 1
            or min(values["M_planet"], values["R_int"], values["T_magma"]) <= 0
            or values["P_surf"] < 0
            or min(values[key] for key in inventory_fields) < 0
        ):
            raise ValueError("Invalid physical reference history")
        if first is None:
            first = values
        for key in energy_fields:
            energy_peaks[key] = max(energy_peaks[key], abs(values[key]))
        previous_time = time
        final = values
        count += 1
    if final is None or count < 2 or final["Time"] <= first["Time"]:
        raise ValueError("PROTEUS reference did not advance simulation time")
    return {
        "status": status,
        "status_code": status_code,
        "rows": count,
        "final": final,
        "native_energy_ledger": {
            "peak_absolute": energy_peaks,
            "final_signed": {key: final[key] for key in energy_fields},
        },
        "volatile_inventory": {
            "hydrogen_retention_fraction": (
                final["H_kg_total"] / first["H_kg_total"] if first["H_kg_total"] > 0 else None
            ),
            "carbon_retention_fraction": (
                final["C_kg_total"] / first["C_kg_total"] if first["C_kg_total"] > 0 else None
            ),
            "initial_volatile_inventory_kg": final["M_vol_initial"],
            "escaped_kg": final["esc_kg_cumulative"],
            "removed_at_desiccation_kg": final["M_desiccated"],
        },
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
            "Native ledger residuals and inventory retention are diagnostics, not independent conservation certification.",
            "Reference comparison, independently justified tolerances and element closure remain required.",
            "External engine dependency revisions must be archived before scientific promotion.",
        ],
    }
    write_json(output_root / "reference_summary.json", result)
    if not result["solidification_criterion_met"]:
        raise RuntimeError("PROTEUS Earth reference did not meet solidification criterion")
    return result
