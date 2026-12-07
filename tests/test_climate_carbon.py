import pytest

from irrimphysics.engines.climate_carbon import candidate_vmr, residuals


def test_background_composition_is_conserved():
    state = {"background_vmr": {"N2": 0.9, "O2": 0.1},
             "background_molar_mass_kg_mol": 0.9*0.028014 + 0.1*0.031998}
    vmr = candidate_vmr(state, 0.01)
    assert sum(vmr.values()) == pytest.approx(1)
    assert vmr["N2"]/vmr["O2"] == pytest.approx(9)
    with pytest.raises(ValueError, match="molar mass"):
        candidate_vmr({**state, "background_molar_mass_kg_mol": 0.03}, 0.01)


def test_coupling_checks_native_and_partition_separately():
    candidate = {"state": {"temperature_k": 290}, "atmosphere":
                 {"pressure_pa": 3e5, "co2_partial_pressure_pa": 300}}
    native = {"temperature_k": 291, "pressure_pa": 3e5,
              "co2_partial_pressure_proxy_pa": 600, "lowest_cell_vmr": {"N2": 0.998, "CO2": 0.002}}
    updated = {"atmosphere": {"co2_partial_pressure_pa": 330}}
    r = residuals(candidate, native, updated, {"N2": 0.999, "CO2": 0.001})
    assert r == pytest.approx({"temperature_k": 1, "co2_partition_relative": 0.1,
                              "co2_native_relative": 1, "surface_pressure_relative": 0,
                              "max_vmr_absolute": 0.001})
