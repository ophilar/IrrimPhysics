from pathlib import Path

import pytest

from irrimphysics.config import load_scenario
from irrimphysics.constants import M_EARTH
from irrimphysics.engines.weathering import weathering_inputs


def state(cfg):
    return {"age_yr": 1e9, "co2_partial_pressure_pa": 120,
            "surface_temperature_k": 290, "mantle_temperature_k": 1600,
            "mobile_water_kg": cfg.planet.mass_earth * M_EARTH * cfg.planet.water_mass_fraction,
            "water_vapor_fraction": 0, "weathering_efold_k": 20, "fluid_co2_kg": 1e18,
            "weathering_exponent": 0.3, "supply_limit_co2_kg_s": 1e5, "ocean_ph": 8,
            "ocean_saturation": 1, "plate_velocity_m_s": 1e-9,
            "mean_molar_mass_kg_mol": 0.028, "source": "analytic test",
            "liquid_water_confirmed": True}


def test_pressure_convention_and_waterworld():
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    args, geometry = weathering_inputs(cfg, state(cfg))
    assert len(args) == 15
    assert geometry["native_uniform_ocean_depth_m"] == pytest.approx(37861.866151)
    assert geometry["native_max_depth_for_land_m"] < geometry["native_uniform_ocean_depth_m"]
    assert geometry["native_ocean_fraction"] == 1
    assert (0.018 / args[-1]) * args[6] / (args[7] * 1000) == pytest.approx(geometry["native_uniform_ocean_depth_m"])


def test_reject_unqualified_liquid_water():
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    value = state(cfg)
    value["liquid_water_confirmed"] = False
    with pytest.raises(ValueError, match="liquid-water"):
        weathering_inputs(cfg, value)
