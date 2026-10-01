from __future__ import annotations

import csv
import json
from math import log, pi
from pathlib import Path

import numpy as np

SIGMA = 5.670374419e-8
M_EARTH = 5.9722e24
R_EARTH = 6.371e6
G = 6.67430e-11
RHO_WATER = 1000.0
ICE_K_COEFF = 651.0

# Physical candidate inputs. These are not story logic.
MASS_EARTH = 0.22
RADIUS_EARTH = 0.665
INITIAL_ORBIT_AU = 6.0
WATER_MASS_FRACTION = 0.0065

# Screening boundary assumptions, explicit and replaceable by higher-fidelity models.
FROZEN_ALBEDO = 0.60
BASAL_MELTING_K = 250.0  # saline/high-pressure-corrected screening value

mesa_path = Path("vendor/spiroid/examples/data/star/evolution/mesa_10.csv")
vpl_path = Path("scenarios/aethel/vplanet/interior/aethel-interior.aethel.forward")
out = Path("outputs/aethel/coupled")
out.mkdir(parents=True, exist_ok=True)

# VPLanet output order:
# Time, TMan, TCore, RadPowerTotal, SurfEnFluxTotal, HflowUMan, HflowCMB, MagMom, RIC
vpl = np.loadtxt(vpl_path)
vpl_age_yr = vpl[:, 0] * 1e9  # VPLanet -Time output is in Gyr
vpl_heat_flux = vpl[:, 4]

mesa = []
with mesa_path.open(newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        age = float(row["age"])
        if age < 1e6:
            continue
        mesa.append({
            "age_yr": age,
            "stellar_mass_solar": float(row["mass"]),
            "stellar_luminosity_solar": float(row["luminosity"]),
            "stellar_radius_solar": float(row["radius"]),
        })

m0 = mesa[0]["stellar_mass_solar"]

mass_kg = MASS_EARTH * M_EARTH
radius_m = RADIUS_EARTH * R_EARTH
gravity = G * mass_kg / radius_m**2
area = 4 * pi * radius_m**2
water_mass = WATER_MASS_FRACTION * mass_kg
water_depth_m = water_mass / (area * RHO_WATER)
basal_water_pressure_pa = RHO_WATER * gravity * water_depth_m

rows = []
for r in mesa:
    age = r["age_yr"]
    stellar_mass = r["stellar_mass_solar"]
    a_au = INITIAL_ORBIT_AU * m0 / stellar_mass
    relative_flux = r["stellar_luminosity_solar"] / (a_au * a_au)
    stellar_flux_w_m2 = 1361.0 * relative_flux
    q_int = float(np.interp(age, vpl_age_yr, vpl_heat_flux))

    # Airless/frozen-boundary radiative temperature used only for the buried-ocean screen.
    absorbed_mean = stellar_flux_w_m2 * (1.0 - FROZEN_ALBEDO) / 4.0
    t_surface = ((absorbed_mean + max(q_int, 0.0)) / SIGMA) ** 0.25

    if t_surface >= BASAL_MELTING_K:
        ice_shell_m = 0.0
        subsurface_ocean_possible = True
    elif q_int > 0:
        ice_shell_m = ICE_K_COEFF * log(BASAL_MELTING_K / max(t_surface, 1.0)) / q_int
        subsurface_ocean_possible = ice_shell_m < water_depth_m
    else:
        ice_shell_m = float("inf")
        subsurface_ocean_possible = False

    rows.append({
        **r,
        "semimajor_axis_au": a_au,
        "irradiance_earth": relative_flux,
        "stellar_flux_w_m2": stellar_flux_w_m2,
        "internal_heat_flux_w_m2": q_int,
        "frozen_boundary_temperature_k": t_surface,
        "conductive_ice_shell_m": ice_shell_m,
        "water_depth_m": water_depth_m,
        "subsurface_ocean_possible": subsurface_ocean_possible,
    })

fields = list(rows[0].keys())
with (out / "history.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)

liquid = [r for r in rows if r["subsurface_ocean_possible"]]
first_liquid = liquid[0]["age_yr"] / 1e9 if liquid else None
last_liquid = liquid[-1]["age_yr"] / 1e9 if liquid else None

def first_crossing(key: str, threshold: float):
    for r in rows:
        if float(r[key]) >= threshold:
            return r["age_yr"] / 1e9
    return None

summary = {
    "planet_mass_earth": MASS_EARTH,
    "planet_radius_earth": RADIUS_EARTH,
    "gravity_m_s2": gravity,
    "water_mass_fraction": WATER_MASS_FRACTION,
    "global_equivalent_water_depth_km": water_depth_m / 1000.0,
    "basal_water_pressure_gpa": basal_water_pressure_pa / 1e9,
    "frozen_albedo_screen": FROZEN_ALBEDO,
    "basal_melting_temperature_k_screen": BASAL_MELTING_K,
    "subsurface_ocean_possible_first_gyr": first_liquid,
    "subsurface_ocean_possible_last_gyr": last_liquid,
    "first_0_5_earth_flux_gyr": first_crossing("irradiance_earth", 0.5),
    "first_1_0_earth_flux_gyr": first_crossing("irradiance_earth", 1.0),
    "first_1_5_earth_flux_gyr": first_crossing("irradiance_earth", 1.5),
    "notes": [
        "Stellar history: MESA track from latest spiroid upstream.",
        "Interior heat: latest VPLanet RadHeat+ThermInt run.",
        "Ice-shell criterion is a conductive screening model, not a convection model.",
        "Atmospheric greenhouse is intentionally excluded here; ExoPlaSim handles climate separately."
    ],
}
(out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))
