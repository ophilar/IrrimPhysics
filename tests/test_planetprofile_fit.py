import pytest

from irrimphysics.engines.planetprofile_fit import (
    TARGET_FIELDS, score_targets, select_shared_salinity, validate_grid,
)


def test_grid_requires_explicit_tolerances():
    grid = {"Tb_K": [260, 250, 260], "wOcean_ppt": [0, 10],
            "absolute_tolerances": dict.fromkeys(TARGET_FIELDS, 1)}
    assert validate_grid(grid)[:2] == ([250, 260], [0, 10])
    grid["absolute_tolerances"]["qSurf_Wm2"] = 0
    with pytest.raises(ValueError):
        validate_grid(grid)


def test_score_reuses_range_violation():
    result = score_targets({"M_kg": 100, "qSurf_Wm2": 0.05},
                           {"Mtot_kg": 97, "qSurf_Wm2": 0.05},
                           {"M_kg": 1, "qSurf_Wm2": 0.01})
    assert result["objective"] == 4
    assert not result["within_tolerances"]
    assert score_targets({"M_kg": 100}, {"Mtot_kg": 99}, {"M_kg": 1})["within_tolerances"]


def test_joint_search_uses_one_salinity_and_covers_all_epochs():
    def trial(salt, age, score, valid=True):
        return {"wOcean_ppt": salt, "age_yr": age, "objective": score,
                "valid": valid, "within_tolerances": score == 0}
    trials = [trial(0, 1, 0), trial(0, 2, 10), trial(10, 1, 2),
              trial(10, 1, 1), trial(10, 2, 0), trial(20, 1, 0),
              trial(20, 2, 0, False)]
    result = select_shared_salinity(trials, [1, 2])
    assert result["wOcean_ppt"] == 10
    assert result["objective"] == 1
    assert not result["within_tolerances"]
    assert select_shared_salinity(trials, [1, 2, 3]) is None
