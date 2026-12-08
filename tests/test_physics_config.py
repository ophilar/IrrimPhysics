from pathlib import Path

from irrimphysics.config import load_scenario
from irrimphysics.physics.epochs import select_physical_epochs
from irrimphysics.physics.planet import planet_metrics
from irrimphysics.physics.stellar import StellarState
from irrimphysics.validation import validate_physics


SCENARIO = Path("scenarios/aethel/physical.yaml")


def test_aethel_scenario_is_valid():
    cfg = load_scenario(SCENARIO)
    assert abs(sum(cfg.atmosphere.dry_vmr.values()) - 1.0) < 1e-9
    assert cfg.planet.initial_semimajor_axis_au == 6.0


def test_aethel_baseline_is_near_half_g():
    cfg = load_scenario(SCENARIO)
    m = planet_metrics(cfg)
    assert 0.48 < m.gravity_earth < 0.52
    assert not m.high_pressure_ice_screen


def test_physics_preflight_has_no_failures():
    cfg = load_scenario(SCENARIO)
    assert not [x for x in validate_physics(cfg) if x.status == "fail"]


def test_epoch_selector_interpolates_rising_crossing():
    states = [
        StellarState(1.0, 1.0, 1.0, 1.0, 5772.0, 6.0, 0.5),
        StellarState(2.0, 1.0, 2.0, 4.0, 5772.0, 6.0, 1.5),
    ]
    epochs = select_physical_epochs(states, [1.0])
    crossing = next(x for x in epochs if x["kind"] == "flux_crossing" and x["direction"] == "rising")
    assert crossing["age_yr"] == 1.5
    assert crossing["irradiance_earth"] == 1.0


def test_moon_screen_exact_hill_inequality():
    from fractions import Fraction
    from math import nextafter,inf
    from irrimphysics.constants import AU_M,M_EARTH,M_SUN
    from irrimphysics.physics.moon import moon_stability_screen
    cfg=load_scenario(SCENARIO)
    axis=Fraction(cfg.planet.initial_semimajor_axis_au)*Fraction(AU_M)
    mass=Fraction(cfg.planet.mass_earth)*Fraction(M_EARTH)
    star=Fraction(cfg.star.initial_mass_solar)*Fraction(M_SUN)
    limit=float(Fraction(.4895)*axis)*(float(mass/(3*star)))**(1/3)/1000
    for km in (nextafter(limit,0.),limit,nextafter(limit,inf)):
        moon=cfg.moon.model_copy(update={"enabled":True,"mass_earth":.001,"semimajor_axis_km":km})
        candidate=cfg.model_copy(update={"moon":moon})
        expected=3*star*(Fraction(km)*1000)**3 < mass*(Fraction(.4895)*axis)**3
        assert moon_stability_screen(candidate).inside_prograde_stability_screen==expected
