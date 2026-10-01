from __future__ import annotations

import csv
import json
import math
from pathlib import Path

SIGMA = 5.670374419e-8
S0 = 1361.0
RHO_WATER = 1000.0
ICE_K_COEFF = 651.0
M_EARTH = 5.9722e24
R_EARTH = 6.371e6
G = 6.67430e-11

MASS_EARTH = 0.22
RADIUS_EARTH = 0.665
WATER_FRACTION = 0.0065
ALBEDOS = [0.25, 0.35, 0.50, 0.65]
GREENHOUSE_OFFSETS_K = [0.0, 20.0, 40.0]

ROOT = Path(".")
TRACK = ROOT / "vendor/spiroid/examples/data/star/evolution/mesa_10.csv"
VPL_DIR = ROOT / "outputs/aethel/vplanet"
OUT = ROOT / "outputs/aethel/coupled"
OUT.mkdir(parents=True, exist_ok=True)

def load_mesa():
    rows=[]
    with TRACK.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            age=float(r["age"])
            if age < 1e6:
                continue
            mass=float(r["mass"])
            lum=float(r["luminosity"])
            a=6.0*float(rows[0]["stellar_mass_solar"])/mass if rows else 6.0
            rows.append({
                "age_yr": age,
                "stellar_mass_solar": mass,
                "stellar_luminosity_solar": lum,
                "semimajor_axis_au": a,
            })
    m0=rows[0]["stellar_mass_solar"]
    for r in rows:
        r["semimajor_axis_au"]=6.0*m0/r["stellar_mass_solar"]
        r["irradiance_earth"]=r["stellar_luminosity_solar"]/r["semimajor_axis_au"]**2
    return rows

def load_vplanet():
    files = sorted(VPL_DIR.glob("*.forward"))
    if not files:
        raise RuntimeError(f"No VPLanet .forward output found in {VPL_DIR}")
    preferred = [p for p in files if "aethel" in p.name.lower()]
    path = preferred[0] if preferred else files[0]
    rows=[]
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            vals=line.split()
            # Output order: Time TMan TCore RadPowerTotal SurfEnFluxTotal HflowUMan HflowCMB RIC
            if len(vals) < 8:
                continue
            rows.append({
                "age_yr": float(vals[0]),
                "surface_heat_flux_w_m2": float(vals[4]),
                "mantle_temperature_k": float(vals[1]),
                "core_temperature_k": float(vals[2]),
                "radiogenic_power_w": float(vals[3]),
            })
    if not rows:
        raise RuntimeError(f"No VPLanet output parsed from {path}")
    return rows

def nearest(rows, age):
    return min(rows, key=lambda r: abs(r["age_yr"]-age))

planet_mass=MASS_EARTH*M_EARTH
planet_radius=RADIUS_EARTH*R_EARTH
g=G*planet_mass/planet_radius**2
water_depth=WATER_FRACTION*planet_mass/(4*math.pi*planet_radius**2*RHO_WATER)

mesa=load_mesa()
vp=load_vplanet()

coupled=[]
for s in mesa:
    age=s["age_yr"]
    # VPLanet interior simulation currently ends at 10.5 Gyr; use its last state thereafter
    # rather than extrapolating thermal evolution.
    p=nearest(vp, min(age, vp[-1]["age_yr"]))
    F=S0*s["irradiance_earth"]
    row={**s, **{k:v for k,v in p.items() if k!="age_yr"}}
    for A in ALBEDOS:
        teq=(F*(1-A)/(4*SIGMA))**0.25
        for gh in GREENHOUSE_OFFSETS_K:
            ts=teq+gh
            key=f"A{A:.2f}_G{gh:.0f}"
            row[f"surface_temp_{key}_k"]=ts
            # Conductive ice shell thickness using k(T)=651/T and a pressure-depressed
            # basal melt screening temperature of 250 K.
            q=max(p["surface_heat_flux_w_m2"],1e-9)
            if ts >= 250.0:
                ice=0.0
            else:
                ice=ICE_K_COEFF*math.log(250.0/max(ts,1.0))/q
            row[f"ice_shell_{key}_m"]=max(0.0,ice)
            row[f"subsurface_liquid_{key}"]=ice < water_depth
            row[f"surface_liquid_screen_{key}"]=273.15 <= ts <= 373.15
    coupled.append(row)

with (OUT/"history.jsonl").open("w",encoding="utf-8") as f:
    for r in coupled:
        f.write(json.dumps(r)+"\n")

summary={
    "planet": {
        "mass_earth": MASS_EARTH,
        "radius_earth": RADIUS_EARTH,
        "water_mass_fraction": WATER_FRACTION,
        "global_equivalent_water_depth_km": water_depth/1000,
        "surface_gravity_m_s2": g,
    },
    "climate_grid": [],
}
for A in ALBEDOS:
    for gh in GREENHOUSE_OFFSETS_K:
        key=f"A{A:.2f}_G{gh:.0f}"
        surface=[r for r in coupled if r[f"surface_liquid_screen_{key}"]]
        sub=[r for r in coupled if r[f"subsurface_liquid_{key}"]]
        summary["climate_grid"].append({
            "albedo":A,
            "greenhouse_offset_k":gh,
            "surface_liquid_first_gyr": surface[0]["age_yr"]/1e9 if surface else None,
            "surface_liquid_last_gyr": surface[-1]["age_yr"]/1e9 if surface else None,
            "surface_liquid_span_myr": (surface[-1]["age_yr"]-surface[0]["age_yr"])/1e6 if surface else 0,
            "subsurface_liquid_first_gyr": sub[0]["age_yr"]/1e9 if sub else None,
            "subsurface_liquid_last_gyr": sub[-1]["age_yr"]/1e9 if sub else None,
        })

(OUT/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
print(json.dumps(summary,indent=2))
