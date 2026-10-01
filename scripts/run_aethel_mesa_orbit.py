from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from irrimphysics.config import load_scenario
from irrimphysics.io import write_csv, write_json
from irrimphysics.physics.stellar import load_mesa_history

cfg = load_scenario("scenarios/aethel/physical.yaml")
states = load_mesa_history(cfg, Path.cwd())
out = Path(cfg.execution.output_root)
out.mkdir(parents=True, exist_ok=True)

rows = [asdict(x) for x in states]
write_csv(out / "stellar_history.csv", rows)
write_json(
    out / "stellar_summary.json",
    {
        "final_age_gyr": states[-1].age_yr / 1e9,
        "final_mass_solar": states[-1].mass_solar,
        "final_semimajor_axis_au": states[-1].semimajor_axis_au,
        "peak_irradiance_earth": max(x.irradiance_earth for x in states),
        "max_stellar_radius_solar": max(x.radius_solar for x in states),
    },
)
