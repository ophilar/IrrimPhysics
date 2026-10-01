from __future__ import annotations

from pathlib import Path
import numpy as np

TARGET_AGE_GYR = 11.617800269019505
MASS_EARTH = 0.22
RADIUS_EARTH = 0.665
R_EARTH = 6.371e6
G_EARTH = 9.80665

vpl = np.loadtxt("scenarios/aethel/vplanet/interior/aethel-interior.aethel.forward")
age_gyr = vpl[:, 0]
heat = vpl[:, 4]
q_int = float(np.interp(TARGET_AGE_GYR, age_gyr, heat))

radius_m = RADIUS_EARTH * R_EARTH
gravity = G_EARTH * MASS_EARTH / (RADIUS_EARTH**2)

# At this MESA epoch.
flux = 1377.7702215019406
teff = 4537.131834417058

# 3 bar candidate atmosphere. H2O=1% is only an initial state; AGNI ocean/rainout
# physics may alter it during convergence. O2 is the story constraint.
o2 = 0.08
co2 = 0.0004
h2o = 0.01
n2 = 1.0 - o2 - co2 - h2o

cfg = f"""title = "Aethel 1x-Earth-flux screening"

[planet]
    tmp_surf         = 290.0
    instellation     = {flux}
    albedo_b         = 0.0
    s0_fact          = 0.25
    zenith_angle     = 60.0
    surface_material = "greybody"
    albedo_s         = 0.07
    radius           = {radius_m}
    gravity          = {gravity}
    flux_int         = {q_int}
    roughness        = 1.0e-4
    wind_speed       = 10.0
    skin_k           = 2.0
    skin_d           = 0.01
    tmp_magma        = 1700.0
    star_Teff        = {teff}

[files]
    input_sf   = "vendor/agni/res/spectral_files/Dayspring/16/Dayspring.sf"
    input_star = "blackbody"
    output_dir = "outputs/aethel/agni/1x"

[composition]
    p_surf      = 3.0
    p_top       = 1e-5
    vmr_dict    = {{ N2={n2}, O2={o2}, CO2={co2}, H2O={h2o} }}
    condensates = ["H2O"]

[execution]
    clean_output  = true
    verbosity     = 1
    max_steps     = 300
    max_runtime   = 600
    num_levels    = 44
    solution_type = 3
    solver        = "newton"
    dx_max        = 50.0
    initial_state = ["dry", "sat", "H2O"]
    linesearch    = 2
    easy_start    = true
    grey_start    = true
    converge_atol = 1.0
    converge_rtol = 1e-2
    converge_type = 2
    perturb_all   = true

[physics]
    chemistry       = false
    continua        = true
    rayleigh        = true
    aerosol         = false
    cloud           = false
    overlap_method  = "ee"
    real_gas        = false
    thermo_funct    = true
    sensible_heat   = true
    conduction      = true
    latent_heat     = true
    convection      = true
    convection_crit = "s"
    rainout         = true
    oceans          = true
    coldtrap        = true
    demixing        = false
    evap_efficiency = 0.05
    grey_lw         = 1e-4
    grey_sw         = 1e-5

[plots]
    at_runtime      = false
    temperature     = false
    fluxes          = false
    contribution    = false
    optical_depth   = false
    emission        = false
    albedo          = false
    mixing_ratios   = false
    animate         = false
    height          = false
    cloud           = false
    aerosol_optics  = false
"""

out = Path("scenarios/aethel/agni")
out.mkdir(parents=True, exist_ok=True)
(out / "1x.toml").write_text(cfg, encoding="utf-8")
print(f"internal heat flux at {TARGET_AGE_GYR:.6f} Gyr = {q_int:.8f} W/m2")
print(out / "1x.toml")
