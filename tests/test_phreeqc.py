import pytest

from irrimphysics.engines.phreeqc import compare_selected, read_selected


def test_selected_reaction_steps(tmp_path):
    path = tmp_path / "ex5.sel"
    path.write_text("sim state step pH calcite\n1 i_soln -99 7 0\n1 react 1 8.2 9.99\n1 react 2 8.1 9.98\n")
    rows = read_selected(path, ["pH", "calcite"])
    assert len(rows) == 2
    assert rows[-1]["values"]["calcite"] == 9.98
    assert compare_selected(rows, rows) == {"pH": 0, "calcite": 0}
    with pytest.raises(ValueError, match="steps"):
        compare_selected(rows, rows[:1])


@pytest.mark.parametrize("body", ["1 react 1 nan 9.99", "1 react 1 8.2",
                                  "1 react 1 8.2 9.99\n1 react 1 8.1 9.98",
                                  "1 i_soln -99 7 0"])
def test_reject_invalid_selected_output(tmp_path, body):
    path = tmp_path / "invalid.sel"
    path.write_text("sim state step pH calcite\n" + body)
    with pytest.raises(ValueError):
        read_selected(path, ["pH", "calcite"])
