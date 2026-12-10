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


def test_single_epoch_native_qualification_preserves_invalid_call_budget():
    from irrimphysics.engines.planetprofile_fit import qualify_single_epoch
    calls = []
    def evaluate(salt, age, tb):
        calls.append((salt, age, tb))
        trial = {"wOcean_ppt": salt, "age_yr": age, "Tb_K": tb,
                 "valid": len(calls) % 2 == 0}
        if trial["valid"]:
            trial.update({"objective": 4, "within_tolerances": False,
                          "residuals": {"qSurf_Wm2": {"residual": 3}}})
        else:
            trial["reason"] = "native invalid"
        return trial

    budgets = []
    def proposal(catalogue, observations, covariance, **options):
        budgets.append(options["evaluation_budget"])
        assert all(values == (3.0,) for _,values in observations)
        assert options["bounds"] == [(-1,1)]
        assert options["prior_variances"] == [100.0]
        assert covariance(catalogue[0],catalogue[0]) == 1
        chosen = catalogue[options["initial_index"]] if not observations else next(
            point for point in catalogue if point not in {key for key,_ in observations})
        return {"coordinate": chosen, "stopping": {"shouldStop": False}}

    report = qualify_single_epoch([240,250,260], [0,10], 1, evaluate,
        {"qSurf_Wm2": 1}, max_evaluations=4, seed=3, prior_variance=100, propose=proposal)
    native, shared = report["runs"]
    for row in (native, shared):
        assert row["actual_evaluations"] == 4
        assert row["invalid_evaluations"] == 2
        assert row["first_feasible_evaluation"] is None
        assert len({(t["wOcean_ppt"],t["Tb_K"]) for t in row["trials"]}) == 4
    assert native["trials"][0]["Tb_K"] == shared["trials"][0]["Tb_K"]
    assert native["trials"][0]["wOcean_ppt"] == shared["trials"][0]["wOcean_ppt"]
    assert budgets == [4,3,3,2]


def test_single_epoch_native_qualification_stops_at_measured_feasibility():
    from irrimphysics.engines.planetprofile_fit import qualify_single_epoch
    def evaluate(salt, age, tb):
        return {"wOcean_ppt": salt, "age_yr": age, "Tb_K": tb, "valid": True,
                "objective": 0, "within_tolerances": True,
                "residuals": {"qSurf_Wm2": {"residual": 0}}}
    def propose(catalogue, observations, covariance, **options):
        return {"coordinate": catalogue[options["initial_index"]],
                "stopping": {"shouldStop": False}}
    report = qualify_single_epoch([240,250], [0,10], 1, evaluate,
        {"qSurf_Wm2": 1}, max_evaluations=2, seed=3, prior_variance=100, propose=propose)
    for row in report["runs"]:
        assert row["actual_evaluations"] == row["first_feasible_evaluation"] == 1
        assert row["termination_reason"] == "tolerances_met"


def test_single_epoch_qualification_with_installed_shared_engine():
    """Exercise the real transport when the pinned wheel and Node are installed."""
    from shutil import which
    if which("node") is None:
        pytest.skip("Requires the approved Node runtime")
    engine = pytest.importorskip("fluxcommon_optimization")
    from irrimphysics.engines.planetprofile_fit import qualify_single_epoch

    tb_values = [240, 250, 260, 270]
    salinities = [0, 10, 20, 30]
    fields = tuple(sorted(TARGET_FIELDS))
    tolerances = dict.fromkeys(fields, 1)

    def evaluate(salt, age, tb):
        x, y = salinities.index(salt), tb_values.index(tb)
        trial = {"wOcean_ppt": salt, "age_yr": age, "Tb_K": tb,
                 "valid": (x+y) % 5 != 0}
        if not trial["valid"]:
            return trial | {"reason": "synthetic invalid point"}
        residuals = (0., 0., (x-2)*3., 0., 0., (y-1)*4.)
        objective = sum(max(0, abs(v)-1)**2 for v in residuals)
        return trial | {"objective": objective, "within_tolerances": objective == 0,
                        "residuals": {k: {"residual": v}
                                      for k, v in zip(fields, residuals, strict=True)}}

    report = qualify_single_epoch(tb_values, salinities, 1, evaluate, tolerances,
        max_evaluations=7, seed=0, prior_variance=100,
        propose=engine.propose_feasible_catalogue)
    native, shared = report["runs"]
    assert (native["trials"][0]["wOcean_ppt"], native["trials"][0]["Tb_K"]) == (
        shared["trials"][0]["wOcean_ppt"], shared["trials"][0]["Tb_K"])
    for row in (native, shared):
        assert 1 <= row["actual_evaluations"] <= 7
        assert row["actual_evaluations"] == len({
            (t["wOcean_ppt"], t["Tb_K"]) for t in row["trials"]})
        assert row["invalid_evaluations"] == sum(not t["valid"] for t in row["trials"])
    assert shared["first_feasible_evaluation"] == shared["actual_evaluations"] == 5
    assert shared["termination_reason"] == "tolerances_met"
