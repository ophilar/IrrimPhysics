import pytest

from irrimphysics.engines.escape_ledger import escape_transfers
from irrimphysics.physics.reservoirs import evolve_reservoirs
from irrimphysics.constants import YEAR_S


def snapshot():
    return {"age_yr":1, "engine_version":"native-test", "flags":{"example":True},
            "element_escape_kg_s":{"H":1, "O":2, "C":3, "N":4}, "total_escape_kg_s":10}


def test_all_elements_conserve():
    elements = {"H","O","C","N"}
    transfers = escape_transfers(snapshot(),age_yr=1,elements=elements,
                                 accepted_flags={"example":True},source="test")
    result = evolve_reservoirs({"initial_age_yr":1,
        "initial_kg":{"atmosphere":dict.fromkeys(elements,10*YEAR_S),
                      "space":dict.fromkeys(elements,0)},
        "intervals":[{"end_age_yr":2,"transfers":transfers}]})
    assert result["history"][-1]["inventory_kg"]["space"] == {
        "H":YEAR_S,"O":2*YEAR_S,"C":3*YEAR_S,"N":4*YEAR_S}
    assert result["history"][-1]["closure_kg"] == dict.fromkeys(elements,0)


@pytest.mark.parametrize("change,match", [
    ({"age_yr":2},"interval start"),
    ({"accepted_flags":{"example":False}},"reviewed flags"),
    ({"elements":{"H","O","C"}},"untracked elements")])
def test_reject_stale_or_incomplete_escape(change,match):
    args = {"age_yr":1,"elements":{"H","O","C","N"},
            "accepted_flags":{"example":True},"source":"test"}
    args.update(change)
    with pytest.raises(ValueError,match=match):
        escape_transfers(snapshot(),**args)
