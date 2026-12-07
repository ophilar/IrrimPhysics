import pytest
from irrimphysics.engines.parcel_restart import restart_text, unchanged_parcel


def raw():
    return ("SOLUTION_RAW 1\n  -total_h 2\n"
            "EQUILIBRIUM_PHASES_RAW 1\n  -component Calcite\n"
            "GAS_PHASE_RAW 1\n  -type 0\n  -component CO2(g)\n"
            "USE reaction none\nEND\n")


def test_native_checkpoint_replay():
    text = restart_text(raw())
    assert "SOLUTION_RAW 1" in text
    assert "USE" not in text and "END" not in text
    assert restart_text(text) == text


@pytest.mark.parametrize("change",[
    lambda x:x.replace("GAS_PHASE_RAW 1","GAS_PHASE_RAW 2"),
    lambda x:x.replace("GAS_PHASE_RAW 1","GAS_PHASE_RAW 1\nGAS_PHASE_RAW 1"),
    lambda x:x.replace("  -type 0","  INCLUDE$ other.dat"),
    lambda x:x.replace("  -type 0","  -type 0; END"),
    lambda x:x.replace("EQUILIBRIUM_PHASES_RAW 1","")])
def test_reject_unexpected_checkpoint(change):
    with pytest.raises(ValueError):
        restart_text(change(raw()))


def test_restart_scope():
    before = {"atmosphere":{"C":1},"ocean":{"C":2},"rock":{"C":3},"space":{"C":4}}
    unchanged_parcel(before,{**before,"space":{"C":5}},{"atmosphere","ocean","rock"})
    with pytest.raises(ValueError,match="Changed parcel"):
        unchanged_parcel(before,{**before,"atmosphere":{"C":0}},{"atmosphere","ocean","rock"})
