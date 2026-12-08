import pytest
from irrimphysics.engines.closed_parcel import phase_balance, build_case


def values():
    return {"C_total":10, "C_aqueous":3, "C_gas":2, "C_solid":5, "C_other":0}


def test_finite_phase_balance():
    result = phase_balance(values(),{"C":10},relative=1e-8,absolute_mol=0)
    assert result["C"]["phase_mol"]["solid"] == 5
    assert result["C"]["residual_mol"] == 0


@pytest.mark.parametrize("key,value", [("C_total",11),("C_solid",4),("C_other",1),("C_gas",-1)])
def test_reject_bad_phase_balance(key,value):
    data = values()
    data[key] = value
    with pytest.raises(ValueError):
        phase_balance(data,{"C":10},relative=1e-8,absolute_mol=0)


def state():
    return {"water_kg":1,"temperature_c":25,"aqueous_pressure_atm":1,
            "headspace_l":1,"initial_ph":7,"initial_pe":4,"source":"test parcel",
            "aqueous_mol_per_kg_water":{"Ca":.001},
            "initial_gas_partial_pressure_atm":{"CO2(g)":.01,"H2O(g)":0},
            "initial_mineral_mol":{"Calcite":.01},
            "expected_element_mol":{"C":.01,"Ca":.011,"H":111,"O":56}}


def test_native_case_is_finite():
    case, columns = build_case(state())
    assert "-fixed_volume" in case
    assert "Calcite 0 0.01" in case
    assert 'SYS("C", zcount, zname$, ztype$, zamount)' in case
    assert "C_solid" in columns
    assert case.count("\nEND\n") == 2
    s = state()
    s["initial_mineral_mol"] = {"CO2(g)":1}
    with pytest.raises(ValueError):
        build_case(s)


def test_reaction_temperature_preserves_initial_state():
    case, columns = build_case(state(),target_pressure_atm=2,target_temperature_k=310)
    assert "temp 25" in case and "-temperature 25" in case
    assert "REACTION_PRESSURE 1" in case and "REACTION_TEMPERATURE 1" in case
    assert 'PUNCH GAS("CO2(g)")' in case
    assert "temperature_k" in columns


def test_phase_partition_residual_survives_rounding_of_large_inventory():
    data={"C_total":1e16,"C_aqueous":1e16,"C_gas":1.,"C_solid":0.,"C_other":0.}
    with pytest.raises(ValueError,match="does not close"):
        phase_balance(data,{"C":1e16},relative=5e-17,absolute_mol=0.)
    row=phase_balance(data,{"C":1e16},relative=2e-16,absolute_mol=0.)["C"]
    assert row["partition_residual_mol"]==1.
