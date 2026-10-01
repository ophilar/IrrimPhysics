from __future__ import annotations
import json, sys
from pathlib import Path

path = Path(sys.argv[1])
rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
if not rows:
    raise SystemExit("No simulation rows")

first, last = rows[0], rows[-1]
print("rows:", len(rows))
print("first:")
print(json.dumps(first, indent=2, sort_keys=True))
print("last:")
print(json.dumps(last, indent=2, sort_keys=True))
