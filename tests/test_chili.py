from pathlib import Path

import pytest

from irrimphysics.engines.chili import FIELDS, MODELS, compare_earth, read_history


def history(path: Path, rows: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("t(yr)," + ",".join(FIELDS) + "\n" + rows)


def test_comparison_uses_common_time_and_volume_fraction(tmp_path):
    candidate = tmp_path / "candidate.csv"
    history(candidate, "0,3000,3000,1,100\n10,1000,1000,0,300\n")
    for i, model in enumerate(MODELS):
        p = tmp_path / "intercomparison" / "outputs" / model / f"evolution-{model}-earth-data.csv"
        history(p, f"0,{2900+i*50},3000,1,100\n10,1100,1000,0.2,300\n")
    result = compare_earth(candidate, tmp_path, [5, 20])
    a, b = result["samples"]
    assert len(a["reference_models"]) == 6
    assert a["comparisons"]["T_surf(K)"]["candidate"] == 2000
    assert a["comparisons"]["T_surf(K)"]["within_envelope"]
    assert not a["comparisons"]["phi(vol_frac)"]["within_envelope"]
    assert b["candidate"] is None and b["comparisons"] == {}


def test_duplicate_time_uses_last_state(tmp_path):
    p = tmp_path / "history.csv"
    history(p, "0,3000,3000,1,100\n0,2900,2900,1,100\n10,1000,1000,0,300\n")
    times, states = read_history(p)
    assert times == [0, 10]
    assert states[0]["T_surf(K)"] == 2900


def test_reversed_time_rejected(tmp_path):
    p = tmp_path / "history.csv"
    history(p, "10,3000,3000,1,100\n0,1000,1000,0,300\n")
    with pytest.raises(ValueError, match="Nonmonotonic"):
        read_history(p)
