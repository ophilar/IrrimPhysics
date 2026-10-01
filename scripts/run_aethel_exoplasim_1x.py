from __future__ import annotations

from pathlib import Path
import json

REPO_ROOT = Path.cwd().resolve()
import numpy as np
import exoplasim as exo

G_EARTH = 9.80665
mass_earth = 0.22
radius_earth = 0.665
gravity = G_EARTH * mass_earth / radius_earth**2

# MESA-derived ~1 Earth-flux crossing for the current 6 AU solution.
irradiance_earth = 1.0123219849389717
flux_w_m2 = 1361.0 * irradiance_earth
stellar_teff_k = 4537.131834417058

# Candidate atmosphere: exactly 3 bar total, 8% O2.
# CO2 = 400 ppmv is a screening parameter, not a canon value.
pressure_bar = 3.0
p_o2 = 0.08 * pressure_bar
p_co2 = pressure_bar * 400e-6
p_n2 = pressure_bar - p_o2 - p_co2

out = Path("outputs/aethel/exoplasim")
out.mkdir(parents=True, exist_ok=True)

model = exo.Model(
    workdir="outputs/aethel/exoplasim/work",
    modelname="aethel_1x",
    resolution="T21",
    layers=10,
    ncpus=4,
    outputtype=".npz",
)

model.configure(
    flux=flux_w_m2,
    startemp=stellar_teff_k,
    pN2=p_n2,
    pO2=p_o2,
    pCO2=p_co2,
    pressurebroaden=True,
    gravity=gravity,
    radius=radius_earth,
    rotationperiod=1.0,
    eccentricity=0.0167,
    obliquity=23.5,
    fixedorbit=True,
    aquaplanet=True,
    seaice=True,
    orography=0.0,
    snapshots=0,
)

try:
    balanced = model.runtobalance(
        threshold=5e-4,
        baseline=20,
        maxyears=80,
        minyears=30,
        crashifbroken=True,
        clean=True,
    )
except Exception:
    import traceback
    traceback.print_exc()
    crash_root = REPO_ROOT / "outputs/aethel/exoplasim"
    for p in sorted(crash_root.rglob("*")):
        if p.is_file() and p.stat().st_size < 200_000:
            print(f"\n===== {p} =====")
            try:
                print(p.read_text(errors="replace"))
            except Exception:
                pass
    raise

ts = model.gethistory("ts", mean=True)
summary = {
    "balanced": bool(balanced),
    "years_run": int(model.currentyear),
    "surface_temperature_k_final": float(ts[-1]),
    "surface_temperature_c_final": float(ts[-1] - 273.15),
    "gravity_m_s2": gravity,
    "radius_earth": radius_earth,
    "flux_w_m2": flux_w_m2,
    "irradiance_earth": irradiance_earth,
    "stellar_teff_k": stellar_teff_k,
    "pressure_bar": pressure_bar,
    "pN2_bar": p_n2,
    "pO2_bar": p_o2,
    "pCO2_bar": p_co2,
    "rotationperiod_days": 1.0,
    "surface": "aquaplanet screening",
}
(out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))
