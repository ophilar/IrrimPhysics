from pathlib import Path

import pytest

from irrimphysics.config import load_scenario
from irrimphysics.physics.stellar import load_mesa_history


def _track(path: Path, mass: float):
    path.write_text(
        "age,radius,mass,luminosity\n"
        f"1000000,1.0,{mass},1.0\n"
        f"2000000,1.1,{mass},1.2\n",
        encoding="utf-8",
    )


def test_mesa_track_mass_must_match_scenario(tmp_path: Path):
    cfg = load_scenario("scenarios/aethel/physical.yaml")
    track = tmp_path / "track.csv"
    _track(track, 0.8)
    cfg = cfg.model_copy(
        update={"star": cfg.star.model_copy(update={"mesa_track": str(track)})}
    )
    with pytest.raises(ValueError, match="does not match"):
        load_mesa_history(cfg, tmp_path)


def test_mesa_track_produces_orbit_history(tmp_path: Path):
    cfg = load_scenario("scenarios/aethel/physical.yaml")
    track = tmp_path / "track.csv"
    _track(track, 1.0)
    cfg = cfg.model_copy(
        update={"star": cfg.star.model_copy(update={"mesa_track": str(track)})}
    )
    states = load_mesa_history(cfg, tmp_path)
    assert len(states) == 2
    assert states[0].semimajor_axis_au == 6.0
