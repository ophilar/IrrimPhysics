"""Native PHREEQC reaction runs and selected-output comparison."""
from __future__ import annotations

from math import isfinite
from pathlib import Path
import shutil
import subprocess


def read_selected(path: Path, columns: list[str]) -> list[dict]:
    """Read reaction rows with explicit output headings and finite values."""
    with path.open(encoding="utf-8") as stream:
        headings = stream.readline().split()
        required = {"state", "sim", "step", *columns}
        if not columns or len(set(columns)) != len(columns) or not required.issubset(headings) or len(set(headings)) != len(headings):
            raise ValueError("Missing or duplicate PHREEQC selected-output columns")
        rows = []
        for line in stream:
            if not line.strip():
                continue
            tokens = line.split()
            if len(tokens) != len(headings):
                raise ValueError("Malformed selected-output row")
            row = dict(zip(headings, tokens, strict=True))
            if row["state"] != "react":
                continue
            values = {key: float(row[key]) for key in columns}
            if not all(isfinite(v) for v in values.values()):
                raise ValueError("Nonfinite PHREEQC reaction output")
            rows.append({"sim": int(row["sim"]), "step": int(row["step"]), "values": values})
    if not rows or len({(r["sim"], r["step"]) for r in rows}) != len(rows):
        raise ValueError("Missing or ambiguous reaction steps")
    return rows


def compare_selected(actual: list[dict], reference: list[dict]) -> dict:
    if [(r["sim"], r["step"]) for r in actual] != [(r["sim"], r["step"]) for r in reference]:
        raise ValueError("Reference reaction steps do not match")
    if not actual:
        raise ValueError("Empty comparison")
    columns = actual[0]["values"].keys()
    return {key: max(abs(a["values"][key] - b["values"][key])
                     for a, b in zip(actual, reference, strict=True)) for key in columns}


def run_reaction(*, executable: Path, database: Path, case: Path, selected_name: str,
                 columns: list[str], output: Path, reference: Path | None = None) -> dict:
    from irrimphysics.io import write_json
    from irrimphysics.provenance import file_provenance

    if Path(selected_name).name != selected_name or selected_name in ("", ".", "..", "case.pqi",
            "database.dat", "report.out", "run.log", "manifest.json", "summary.json", "stdout.txt", "stderr.txt"):
        raise ValueError("Selected output must have a distinct local filename")
    inputs = {name: file_provenance(path) for name, path in
              {"executable": executable, "database": database, "case": case}.items()}
    if reference is not None:
        inputs["reference"] = file_provenance(reference)
    # Keep the caller's explicit thermodynamic data authoritative.
    # External include files and DATABASE overrides are not supported by this adapter.
    for line in case.read_text(encoding="utf-8").splitlines():
        tokens = line.split("#", 1)[0].split()
        if tokens and tokens[0].upper() in {"DATABASE", "INCLUDE$"}:
            raise ValueError("Use a self-contained case and the explicit database argument")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    for name, destination in (("case", "case.pqi"), ("database", "database.dat")):
        shutil.copyfile(inputs[name]["path"], output / destination)
        if file_provenance(output / destination)["sha256"] != inputs[name]["sha256"]:
            raise RuntimeError("Input changed during archival")
    manifest = {"inputs": inputs, "selected_output": selected_name, "columns": columns}
    write_json(output / "manifest.json", manifest)
    result = subprocess.run([inputs["executable"]["path"], "case.pqi", "report.out",
                             "database.dat", "run.log"], cwd=output, capture_output=True, text=True, timeout=14400)
    (output / "stdout.txt").write_text(result.stdout, encoding="utf-8")
    (output / "stderr.txt").write_text(result.stderr, encoding="utf-8")
    result.check_returncode()
    selected = output / selected_name
    history = read_selected(selected, columns)
    summary = {**manifest, "history": history,
               "outputs": {p.name: file_provenance(p) for p in (selected, output / "report.out")},
               "limitations": ["Native batch-reaction output; no planetary-scale reaction rates inferred.",
                               "Database, activity model and phase domain require independent qualification.",
                               "Open gas/mineral reservoirs are not closed elemental transfers."]}
    if reference is not None:
        summary["peak_absolute_reference_difference"] = compare_selected(
            history, read_selected(reference, columns))
        summary["limitations"].append("Reference differences are reported without invented acceptance tolerances.")
    write_json(output / "summary.json", summary)
    return summary
