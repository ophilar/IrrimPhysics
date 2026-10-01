from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("outputs/aethel/agni")
files = sorted(root.rglob("atm.nc"))
if not files:
    raise SystemExit(f"No atm.nc files under {root}")

results = []
for nc in files:
    txt = subprocess.check_output(["ncdump", "-v", "tmp_surf", str(nc)], text=True)
    line = next(x for x in txt.splitlines() if "tmp_surf =" in x)
    temp = float(line.split("=", 1)[1].strip().rstrip(";"))
    result = {
        "file": str(nc),
        "surface_temperature_k": temp,
        "surface_temperature_c": temp - 273.15,
    }
    (nc.parent / "summary.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    results.append(result)

(root / "summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
print(json.dumps(results, indent=2))
