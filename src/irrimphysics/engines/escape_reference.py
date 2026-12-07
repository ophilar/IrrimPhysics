"""Run the native VPLanet Venus water-loss regression in an isolated output directory."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys

from irrimphysics.io import write_json
from irrimphysics.provenance import file_provenance, python_provenance


CASE = Path("AtmescStellar/VenusWaterLoss")
FILES = ("conftest.py", "benchmark.py", str(CASE / "vpl.in"),
         str(CASE / "sun.in"), str(CASE / "venus.in"),
         str(CASE / "test_VenusWaterLoss.py"))


def run_escape_reference(checkout: Path, output: Path) -> dict:
    checkout = checkout.resolve(strict=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=checkout, text=True).strip():
        raise ValueError("VPLanet reference checkout must be clean")
    sources = {name: checkout / "tests" / name for name in FILES}
    inputs = {name: file_provenance(path) for name, path in sources.items()}
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    for name, path in sources.items():
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        if file_provenance(destination)["sha256"] != inputs[name]["sha256"]:
            raise RuntimeError(f"Reference input changed during copying: {name}")
    command = [sys.executable, "-m", "pytest", "-q", str(CASE / "test_VenusWaterLoss.py"),
               "--junitxml", "regression.xml"]
    manifest = {"case": "VPLanet AtmescStellar/VenusWaterLoss",
                "checkout_commit": commit, "inputs": inputs,
                "runtime": python_provenance(), "command": command}
    write_json(output / "manifest.json", manifest)
    completed = subprocess.run(command, cwd=output, capture_output=True, text=True, timeout=14400)
    (output / "stdout.txt").write_text(completed.stdout, encoding="utf-8")
    (output / "stderr.txt").write_text(completed.stderr, encoding="utf-8")
    completed.check_returncode()
    report = output / "regression.xml"
    from defusedxml import ElementTree
    suites = ElementTree.parse(report, forbid_dtd=True).getroot()
    cases = list(suites.iter("testcase"))
    if not cases or any(any(case.find(tag) is not None for tag in ("failure", "error", "skipped"))
                        for case in cases):
        raise RuntimeError("Native escape regression did not execute all selected checks")
    artifacts = {str(p.relative_to(output)): file_provenance(p)
                 for p in sorted((output / CASE).glob("*"))
                 if p.is_file() and p.suffix in {".log", ".forward", ".backward"}}
    if not any(name.endswith(".venus.forward") for name in artifacts):
        raise RuntimeError("Native Venus forward output is missing")
    result = {**manifest, "passed_checks": len(cases),
              "regression_report": file_provenance(report), "outputs": artifacts,
              "limitations": ["Upstream numerical regression, not independent physical validation.",
                              "Water photolysis and oxygen uptake in the Venus reference do not model a nitrogen-oxygen atmosphere.",
                              "Post-main-sequence XUV forcing and nonthermal escape require separate qualification."]}
    write_json(output / "summary.json", result)
    return result
