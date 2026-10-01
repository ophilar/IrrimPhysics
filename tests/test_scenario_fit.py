import numpy as np

from irrimphysics.config import load_scenario
from irrimphysics.fit.scenario import ScenarioParameter, apply_values


def test_dotted_parameter_update_does_not_mutate_base():
    base = load_scenario("scenarios/aethel/physical.yaml")
    changed = apply_values(
        base,
        (ScenarioParameter("planet.mass_earth", 0.1, 0.6),),
        np.array([0.3]),
    )
    assert base.planet.mass_earth == 0.22
    assert changed.planet.mass_earth == 0.3
