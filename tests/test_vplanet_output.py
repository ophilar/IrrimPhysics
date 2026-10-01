from pathlib import Path

from irrimphysics.engines.vplanet_output import load_interior_history


def test_vplanet_negative_output_units_are_normalized(tmp_path: Path):
    path = tmp_path / "body.forward"
    path.write_text("1.0 3000 6000 10 0.05\n", encoding="utf-8")
    state = load_interior_history(path)[0]
    assert state.age_yr == 1e9
    assert state.radiogenic_power_w == 1e13
    assert state.surface_heat_flux_w_m2 == 0.05
