from __future__ import annotations
import json
import subprocess
from pathlib import Path

nc = Path("outputs/aethel/agni/1x/atm.nc")
if not nc.exists():
    raise SystemExit(f"Missing {nc}")

def ncdump(var: str) -> str:
    return subprocess.check_output(["ncdump", "-v", var, str(nc)], text=True)

txt = ncdump("tmp_surf")
line = next(x for x in txt.splitlines() if "tmp_surf =" in x)
temp = float(line.split("=",1)[1].strip().rstrip(";"))
res = {"surface_temperature_k": temp, "surface_temperature_c": temp - 273.15}
Path("outputs/aethel/agni/1x/summary.json").write_text(json.dumps(res,indent=2),encoding="utf-8")
print(json.dumps(res,indent=2))
