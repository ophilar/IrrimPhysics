from pathlib import Path

import pytest

from irrimphysics.config import load_scenario
from irrimphysics.engines.carbonate import atmosphere_state, M_C, M_CO2, partition_carbon


def test_mixed_column_conserves_mass_and_partial_pressure():
    # One mole of CO2 and one mole of background gas.
    a = atmosphere_state(M_C, 0.028, 0.028, 10, 2)
    assert a["pressure_pa"] == pytest.approx(5 * (M_CO2 + 0.028))
    assert a["co2_vmr"] == pytest.approx(0.5)
    assert a["co2_partial_pressure_pa"] == pytest.approx(a["pressure_pa"] / 2)
    assert a["mean_molar_mass_kg_mol"] == pytest.approx((M_CO2 + 0.028) / 2)


def test_native_surface_partition():
    pytest.importorskip("PyCO2SYS")
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    state = {"mobile_carbon_kg": 2e16, "mixed_ocean_solution_kg": 1e20,
             "background_gas_kg": 1e19, "background_molar_mass_kg_mol": 0.028,
             "temperature_k": 298.15, "salinity": 35, "alkalinity_umol_kg": 2300,
             "source": "Synthetic marine equilibrium qualification",
             "earth_like_seawater_confirmed": True,
             "atmospheric_carbon_fraction_bracket": [1e-8, 1.0]}
    result = partition_carbon(cfg, state)
    assert abs(result["carbon_closure_kg"]) <= 2e8
    assert 0 < result["atmospheric_carbon_kg"] < state["mobile_carbon_kg"]
    assert result["surface_ocean"]["dic"] > 0
    assert 0 < result["atmosphere"]["co2_vmr"] < 1
    with pytest.raises(ValueError, match="calibration"):
        partition_carbon(cfg, {**state, "salinity": 60})
