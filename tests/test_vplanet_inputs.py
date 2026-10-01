from pathlib import Path

from irrimphysics.config import load_scenario
from irrimphysics.engines.vplanet_inputs import write_vplanet_interior_case


def test_vplanet_case_is_generated_from_ssot(tmp_path):
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    path = write_vplanet_interior_case(cfg, tmp_path, stop_time_years=1.2e10)
    text = (tmp_path / "aethel.in").read_text()
    assert path.name == "vpl.in"
    assert "dMass -0.22" in text
    assert "dRadius -0.665" in text
    assert "dSemi -6.0" in text
    expected = cfg.planet.mass_earth * (1.0 - cfg.planet.water_mass_fraction)
    assert f"d40KPowerMan -{expected}" in text
