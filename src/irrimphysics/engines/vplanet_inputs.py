from __future__ import annotations

from pathlib import Path

from irrimphysics.config import ScenarioConfig


def write_vplanet_interior_case(
    cfg: ScenarioConfig,
    directory: str | Path,
    *,
    stop_time_years: float,
) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)

    rock_mass_earth = cfg.planet.mass_earth * (1.0 - cfg.planet.water_mass_fraction)
    rock_scale = (
        rock_mass_earth * cfg.interior.radionuclide_abundance_earth_per_rock_mass
    )

    (directory / "sun.in").write_text(
        f"""sName sun
dMass {cfg.star.initial_mass_solar}
dSemi 0
dEcc 0
dRadius 0.00135
dLuminosity -1
sStellarModel none
saModules stellar
""",
        encoding="utf-8",
    )

    body = f"""sName {cfg.name}
saModules radheat thermint

dMass -{cfg.planet.mass_earth}
dRadius -{cfg.planet.radius_earth}
dRotPeriod -{cfg.planet.rotation_period_days}
dObliquity {cfg.planet.obliquity_deg}
dRadGyra 0.5
dEcc {cfg.planet.eccentricity}
dSemi -{cfg.planet.initial_semimajor_axis_au}

d40KPowerMan -{rock_scale}
d40KPowerCore -{rock_scale}
d40KPowerCrust -{rock_scale}
d232ThPowerMan -{rock_scale}
d232ThPowerCore -{rock_scale}
d232ThPowerCrust -{rock_scale}
d235UPowerMan -{rock_scale}
d235UPowerCore -{rock_scale}
d235UPowerCrust -{rock_scale}
d238UPowerMan -{rock_scale}
d238UPowerCore -{rock_scale}
d238UPowerCrust -{rock_scale}

dTMan {cfg.interior.initial_mantle_temperature_k}
dTCore {cfg.interior.initial_core_temperature_k}
dActViscMan {cfg.interior.mantle_viscosity_activation}

saOutputOrder -Time -TMan -TCore -RadPowerTotal -SurfEnFluxTotal -HflowUMan -HflowCMB -MagMom -RIC
"""
    (directory / f"{cfg.name}.in").write_text(body, encoding="utf-8")

    vpl = f"""sSystemName {cfg.name}-interior
iVerbose 5
bOverwrite 1
saBodyFiles sun.in {cfg.name}.in
sUnitMass solar
sUnitLength AU
sUnitTime YEARS
sUnitAngle d
sUnitTemp K
bDoLog 1
iDigits 8
dMinValue 1e-12
bDoForward 1
bVarDt 1
dEta 0.1
dStopTime {stop_time_years}
dOutputTime {cfg.interior.output_interval_years}
"""
    path = directory / "vpl.in"
    path.write_text(vpl, encoding="utf-8")
    return path
