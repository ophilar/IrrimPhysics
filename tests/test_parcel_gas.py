import pytest
from irrimphysics.engines.parcel_gas import gas_mixture


def balance():
    return {"H":{"phase_mol":{"gas":2}}, "O":{"phase_mol":{"gas":5}},
            "C":{"phase_mol":{"gas":2}}, "N":{"phase_mol":{"gas":6}}}


def test_molecular_balance():
    r = gas_mixture({"H2O(g)":1,"CO2(g)":2,"N2(g)":3},balance(),
                    relative=1e-9,absolute_mol=0)
    assert r["vmr"] == pytest.approx({"H2O":1/6,"CO2":2/6,"N2":3/6})
    assert all(v==0 for v in r["gas_element_residual_mol"].values())


@pytest.mark.parametrize("gas",[
    {"H2O(g)":1,"CO2(g)":2,"N2(g)":2},
    {"H2O(g)":1,"CO2(g)":2,"N2(g)":3,"He(g)":1},
    {"H2O(g)":1,"CO2(g)":2,"nitrogen(g)":3},
    {"H2O(g)":1,"CO2(g)":2,"N2(g)":-3}])
def test_reject_bad_gas_inventory(gas):
    with pytest.raises(ValueError):
        gas_mixture(gas,balance(),relative=1e-9,absolute_mol=0)
