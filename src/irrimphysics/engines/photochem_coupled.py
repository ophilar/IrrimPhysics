"""Qualify the native Photochem bidirectional climate-chemistry benchmark."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
import sys


def inspect_benchmark(data: dict) -> dict:
    """Verify both native solver modes against the upstream benchmark controls."""
    for label, memory in (("damped", 0), ("anderson", 3)):
        run = data[label]
        if run["anderson_memory"] != memory or run["chemistry_converged"] is not True:
            raise ValueError(f"Unqualified coupled chemistry: {label}")
        n = run["iterations"]
        if type(n) is not int or not 1 <= n <= 30 or len(run["history"]) != n:
            raise ValueError(f"Invalid iteration history: {label}")
        for key in ("seconds", "climate_surface_temperature", "photochemical_surface_pressure_bar"):
            if not math.isfinite(run[key]) or run[key] <= 0:
                raise ValueError(f"Invalid {key}: {label}")
        for key in ("temperature_residual", "log10pressure_residual"):
            if not math.isfinite(run[key]) or not 0 <= run[key] <= 1e-3:
                raise ValueError(f"Coupled residual exceeds upstream tolerance: {label} {key}")
        for i, step in enumerate(run["history"], start=1):
            if step["iteration"] != i or step["chemistry_converged"] is not True:
                raise ValueError(f"Incomplete chemical convergence history: {label}")
    comparison = data["comparison"]
    for key in ("max_relative_photochemical_temperature_difference",
                "log10_photochemical_surface_pressure_difference"):
        if not math.isfinite(comparison[key]) or comparison[key] < 0:
            raise ValueError(f"Invalid benchmark comparison: {key}")
    return {"native_benchmark": data, "runtime_speedup": data["damped"]["seconds"] / data["anderson"]["seconds"],
            "map_evaluations_saved": data["damped"]["iterations"] - data["anderson"]["iterations"]}


def run_coupled_reference(checkout: Path, output: Path) -> dict:
    import photochem
    from irrimphysics.io import write_json
    from irrimphysics.provenance import file_provenance, python_provenance

    checkout = checkout.resolve(strict=True)
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=checkout, text=True).strip():
        raise ValueError("Photochem benchmark checkout must be clean")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
    script = checkout / "tests" / "photochem" / "test_coupled.py"
    settings = script.with_name("settings_coupled.yaml")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"case": "Native coupled Earth-like benchmark", "benchmark_commit": commit,
                "installed_engine_version": photochem.__version__, "runtime": python_provenance(),
                "inputs": {"benchmark": file_provenance(script), "settings": file_provenance(settings)}}
    write_json(output / "manifest.json", manifest)
    native = output / "native_benchmark.json"
    subprocess.run([sys.executable, str(script), "--benchmark", "--benchmark-output", str(native)],
                   cwd=checkout, check=True, env={**os.environ, "PYTHONOPTIMIZE": "0"})
    result = {**manifest, **inspect_benchmark(json.loads(native.read_text(encoding="utf-8"))),
              "benchmark_output": file_provenance(native),
              "limitations": ["Native numerical convergence is not independent physical validation.",
                              "Benchmark uses Earth-like inputs, not an Aethel prediction.",
                              "Installed build and generated reaction data require independent qualification."]}
    write_json(output / "summary.json", result)
    return result
