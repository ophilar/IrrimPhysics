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
