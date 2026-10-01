from irrimphysics.fit import Parameter, RangeRequirement, SearchProblem, search
from irrimphysics.model import PhysicalParameters
from irrimphysics.physics import ScreeningSimulator


def test_screening_backend_is_pure_forward_physics():
    simulator = ScreeningSimulator()
    history = simulator.simulate(
        PhysicalParameters(
            planet_mass_earth=0.22,
            planet_radius_earth=0.665,
            initial_semimajor_axis_au=6.0,
            water_mass_fraction=0.0065,
        )
    )
    assert 0.48 < history.states[0].values["surface_gravity_earth"] < 0.52


def test_requirement_fitting_is_separate_from_simulator():
    simulator = ScreeningSimulator()
    problem = SearchProblem(
        base=PhysicalParameters(
            planet_mass_earth=0.22,
            planet_radius_earth=0.7,
            initial_semimajor_axis_au=6.0,
        ),
        parameters=[Parameter("planet_radius_earth", 0.55, 0.85)],
        requirements=[
            RangeRequirement(
                "half-g",
                "surface_gravity_earth",
                minimum=0.495,
                maximum=0.505,
                scale=0.01,
            )
        ],
    )
    result = search(simulator, problem, maxiter=40)
    assert result.success
    assert 0.495 <= result.history.states[-1].values["surface_gravity_earth"] <= 0.505
