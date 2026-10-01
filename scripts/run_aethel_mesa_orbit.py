from __future__ import annotations

import csv
import json
from pathlib import Path

AU_M = 1.495978707e11

TRACK = Path("vendor/spiroid/examples/data/star/evolution/mesa_10.csv")
OUT = Path("outputs/aethel")
OUT.mkdir(parents=True, exist_ok=True)

initial_orbit_au = 6.0
planet_mass_earth = 0.22
planet_radius_earth = 0.665

rows = []
with TRACK.open(newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        age_yr = float(r["age"])
        if age_yr < 1.0e6:
            continue
        rows.append({
            "age_yr": age_yr,
            "stellar_radius_solar": float(r["radius"]),
            "stellar_mass_solar": float(r["mass"]),
            "stellar_luminosity_solar": float(r["luminosity"]),
        })

if not rows:
    raise RuntimeError("No stellar-track rows found.")

m0 = rows[0]["stellar_mass_solar"]
for r in rows:
    # Slow isotropic stellar mass loss: a*M = constant.
    a_au = initial_orbit_au * m0 / r["stellar_mass_solar"]
    r["semimajor_axis_au"] = a_au
    r["irradiance_earth"] = r["stellar_luminosity_solar"] / (a_au * a_au)

fields = list(rows[0].keys())
with (OUT / "stellar_orbit_history.csv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

max_lum = max(rows, key=lambda x: x["stellar_luminosity_solar"])
max_flux = max(rows, key=lambda x: x["irradiance_earth"])
max_radius = max(rows, key=lambda x: x["stellar_radius_solar"])
last = rows[-1]

summary = {
    "model": "MESA stellar track + isotropic adiabatic mass-loss orbit",
    "track": str(TRACK),
    "planet_mass_earth": planet_mass_earth,
    "planet_radius_earth": planet_radius_earth,
    "initial_semimajor_axis_au": initial_orbit_au,
    "initial_stellar_mass_solar": m0,
    "final_age_gyr": last["age_yr"] / 1e9,
    "final_stellar_mass_solar": last["stellar_mass_solar"],
    "final_stellar_luminosity_solar": last["stellar_luminosity_solar"],
    "final_semimajor_axis_au": last["semimajor_axis_au"],
    "max_stellar_radius_solar": max_radius["stellar_radius_solar"],
    "max_stellar_radius_age_gyr": max_radius["age_yr"] / 1e9,
    "max_luminosity_solar": max_lum["stellar_luminosity_solar"],
    "max_luminosity_age_gyr": max_lum["age_yr"] / 1e9,
    "max_irradiance_earth": max_flux["irradiance_earth"],
    "max_irradiance_age_gyr": max_flux["age_yr"] / 1e9,
}
(OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))
