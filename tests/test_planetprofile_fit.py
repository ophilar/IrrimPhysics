import pytest

from irrimphysics.engines.planetprofile_fit import (
    TARGET_FIELDS, score_targets, select_shared_salinity, validate_grid, search_grid,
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


def test_adaptive_search_respects_budget_and_caches():
    calls = []
    def evaluate(salt, age, tb):
        calls.append((salt, age, tb))
        score = 1 + (salt - 10)**2 + (tb - 250)**2
        return {"wOcean_ppt": salt, "age_yr": age, "Tb_K": tb, "valid": True,
                "objective": score, "within_tolerances": False}
    trials, reason = search_grid(list(range(240, 260)), [0, 10, 20], [1, 2], evaluate,
                                 max_evaluations=9, seed=3)
    assert len(calls) == len(set(calls)) == len(trials) == 9
    assert reason == "evaluation_budget"
    assert select_shared_salinity(trials, [1, 2]) is not None


def test_adaptive_stops_at_feasible_candidate_and_exhaustive_remains_available():
    def evaluate(salt, age, tb):
        return {"wOcean_ppt": salt, "age_yr": age, "Tb_K": tb, "valid": True,
                "objective": 0, "within_tolerances": True}
    trials, reason = search_grid([250, 260], [0, 10], [1, 2], evaluate, max_evaluations=4)
    assert len(trials) == 2 and reason == "tolerances_met"
    assert select_shared_salinity(trials, [1, 2])["within_tolerances"]
    trials, reason = search_grid([250, 260], [0, 10], [1, 2], evaluate)
    assert len(trials) == 8 and reason == "grid_exhausted"
    with pytest.raises(ValueError, match="budget"):
        search_grid([250], [0], [1, 2], evaluate, max_evaluations=1)
