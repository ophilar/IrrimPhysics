from irrimphysics.analysis import analyze_climate_samples, boolean_intervals


def test_boolean_intervals():
    rows = [
        {"t": 0, "state": False},
        {"t": 1, "state": True},
        {"t": 2, "state": True},
        {"t": 3, "state": False},
        {"t": 4, "state": True},
    ]
    assert boolean_intervals(rows, time_key="t", state_key="state") == [
        {"start": 1.0, "end": 2.0},
        {"start": 4.0, "end": 4.0},
    ]


def test_climate_transition_bracket():
    results = [
        {
            "epoch": {"age_yr": 1e9, "irradiance_earth": 0.75, "direction": "rising", "target": 0.75},
            "surface_temperature_k_final": 260.0,
            "balanced": True,
        },
        {
            "epoch": {"age_yr": 1.1e9, "irradiance_earth": 1.0, "direction": "rising", "target": 1.0},
            "surface_temperature_k_final": 290.0,
            "balanced": True,
        },
    ]
    analysis = analyze_climate_samples(results)
    assert len(analysis["transition_brackets"]) == 1
    assert analysis["transition_brackets"][0]["from_state"] == "below_liquid_water_freezing_screen"
    assert analysis["transition_brackets"][0]["to_state"] == "liquid_water_temperature_screen"
