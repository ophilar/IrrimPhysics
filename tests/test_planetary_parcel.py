import pytest

from irrimphysics.engines.planetary_parcel import reconcile_phases


def inputs():
    return dict(parcel={"element_balance":{"C":{"total_mol":10,
                      "phase_mol":{"gas":2,"aqueous":3,"solid":5,"other":0}}},
                      "gas_pressure_atm":0.00024/101325},
                inventory={"atmosphere":{"C":1.2},"ocean":{"C":3.6},
                           "rock":{"C":7.2},"space":{"C":5}},
                reservoirs={"gas":"atmosphere","aqueous":"ocean","solid":"rock"},
                molar_masses={"C":.012},copies=100,gravity=10,area=100000,
                element_rtol=1e-8,pressure_rtol=1e-8)


def test_conservative_pressure_matched_redistribution():
    args = inputs()
    result = reconcile_phases(**args)
    assert result["gas_mass_kg"] == pytest.approx(2.4)
    assert result["hydrostatic_pressure_pa"] == pytest.approx(.00024)
    assert result["candidate_inventory_kg"]["space"] == {"C":5}
    assert sum(v["C"] for v in result["candidate_inventory_kg"].values()) == pytest.approx(17)
    assert args["inventory"]["atmosphere"] == {"C":1.2}


def test_reject_pressure_mismatch():
    args = inputs()
    args["parcel"]["gas_pressure_atm"] *= 2
    with pytest.raises(ValueError,match="hydrostatic"):
        reconcile_phases(**args)


def test_reject_inventory_mismatch():
    args = inputs()
    args["inventory"]["rock"]["C"] += 1
    with pytest.raises(ValueError,match="does not close"):
        reconcile_phases(**args)
