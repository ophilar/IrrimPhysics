from pathlib import Path

import pytest

from irrimphysics.config import load_scenario
from irrimphysics.physics.escape import wind_erosion_screen
from irrimphysics.physics.stellar import StellarState


def state(age, mass):
    return StellarState(age, mass, 1, 1, 5772, 6 / mass, 1)


def test_wind_entrainment_uses_adiabatic_mass_integral():
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    full = [state(1, 1), state(2, 0.8), state(3, 0.5)]
    short = [full[0], full[-1]]
    a = wind_erosion_screen(cfg, full, entrainment_efficiencies=[0, 0.2, 0.3])
    b = wind_erosion_screen(cfg, short, entrainment_efficiencies=[0.2])
    assert a["cases"][0]["final"]["remaining_pressure_bar"] == 3
    assert a["cases"][1]["final"] == b["cases"][0]["final"]
    assert a["cases"][2]["lost_fraction"] == pytest.approx(a["cases"][1]["lost_fraction"] * 1.5)
    assert a["cases"][1]["lost_fraction"] > 0


def test_wind_screen_rejects_mass_gain_and_accepts_equal_time_equal_mass():
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    with pytest.raises(ValueError, match="nonincreasing"):
        wind_erosion_screen(cfg, [state(1, 1), state(2, 1.1)], entrainment_efficiencies=[0.2])
    result = wind_erosion_screen(cfg, [state(1, 1), state(1, 1), state(2, 1)],
                                 entrainment_efficiencies=[0.2])
    assert result["cases"][0]["lost_fraction"] == 0
