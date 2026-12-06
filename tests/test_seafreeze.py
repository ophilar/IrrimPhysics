from pathlib import Path

import pytest

from irrimphysics.config import load_scenario
from irrimphysics.engines.seafreeze import basal_water_phase, water_phase
from irrimphysics.physics.planet import planet_metrics


def test_water_phase_rejects_invalid_conditions():
    with pytest.raises(ValueError, match="finite"):
        water_phase(-1, 300)


@pytest.mark.parametrize(("temperature_k", "liquid"), [(300, True), (250, False)])
def test_seafreeze_water_phase_at_atmospheric_pressure(temperature_k, liquid):
    pytest.importorskip("seafreeze.seafreeze")
    assert water_phase(0.101325, temperature_k)["liquid"] is liquid


def test_basal_phase_uses_scenario_pressure():
    pytest.importorskip("seafreeze.seafreeze")
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    result = basal_water_phase(cfg, temperature_k=300)
    assert result["pressure_mpa"] == pytest.approx(
        planet_metrics(cfg).basal_water_pressure_pa / 1e6
        + cfg.atmosphere.surface_pressure_bar / 10
    )
    assert result["temperature_k"] == 300


def test_rows_profile_rejects_missing_water():
    import numpy as np
    from irrimphysics.engines.seafreeze import compare_rows_water_profile

    profile = {
        "radius_m": np.array([1, 2]),
        "pressure_pa": np.array([1e6, 1e5]),
        "temperature_k": np.array([300, 290]),
        "material_id": np.array([1, 2]),
    }
    with pytest.raises(ValueError, match="no water"):
        compare_rows_water_profile(profile)


def test_rows_profile_crosschecks_shared_phase_labels():
    import numpy as np
    from irrimphysics.engines.seafreeze import compare_rows_water_profile

    pytest.importorskip("seafreeze.seafreeze")
    profile = {
        "radius_m": np.array([1, 2, 3, 4]),
        "pressure_pa": np.array([1e7, 1e6, 101325, 101325]),
        "temperature_k": np.array([300, 300, 250, 300]),
        "material_id": np.array([2, -7, -1, -1]),
    }
    result = compare_rows_water_profile(profile)
    assert result["rows_water_nodes"] == 3
    assert result["counts"] == {
        "agree": 1, "disagree": 1, "outside_common_phases": 1, "outside_eos_domain": 0,
    }
    assert result["agreement_fraction"] == 0.5
    assert result["comparable_fraction"] == pytest.approx(2 / 3)
    assert result["rows_surface_boundary"]["temperature_k"] == 300
