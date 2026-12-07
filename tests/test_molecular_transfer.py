import pytest
from irrimphysics.engines.molecular_transfer import gas_transfers


def args():
    return dict(events=[{"from":"mantle","to":"atmosphere","phase":"CO2(g)",
                         "mol_s":2,"source":"qualified gas flux"}],
                gas_mol={"CO2(g)":3,"N2(g)":4},
                participating={"atmosphere","ocean","rock"},
                inventory={r:{"C":1,"O":1,"N":1} for r in
                           ("atmosphere","ocean","rock","mantle","space")},
                masses={"C":.012,"O":.016,"N":.014},copies=10,seconds=5)


def test_inflow():
    rates, updated = gas_transfers(**args())
    assert updated == {"CO2(g)":4,"N2(g)":4}
    assert {t["element"]:t["rate_kg_s"] for t in rates} == pytest.approx({"C":.024,"O":.064})


def test_outflow():
    a = args()
    a["events"][0].update({"from":"atmosphere","to":"space"})
    assert gas_transfers(**a)[1]["CO2(g)"] == 2
    a["events"][0]["mol_s"] = 10
    with pytest.raises(ValueError,match="exhausted"):
        gas_transfers(**a)


@pytest.mark.parametrize("change",[{"from":"ocean"},{"from":"space"},{"phase":"CH4(g)"}])
def test_reject_unqualified_transfer(change):
    a = args()
    a["events"][0].update(change)
    with pytest.raises(ValueError,match="unsupported"):
        gas_transfers(**a)
