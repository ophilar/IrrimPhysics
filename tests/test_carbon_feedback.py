import pytest

from irrimphysics.constants import YEAR_S
from irrimphysics.engines.carbon_feedback import equilibrate_carbon, advance_carbon


def inventory():
    return {"atmosphere": {"C": 20}, "mixed": {"C": 30},
            "mantle": {"C": 50}, "space": {"C": 0}}


def test_equilibrium_projection_conserves_original_total():
    result = equilibrate_carbon(inventory(), "mixed",
        {"atmospheric_carbon_kg": 12, "ocean_carbon_kg": 38.00000001})
    assert result["atmosphere"]["C"] == 12
    assert result["mixed"]["C"] == 38
    assert sum(v["C"] for v in result.values()) == 100
    with pytest.raises(ValueError, match="inconsistent"):
        equilibrate_carbon(inventory(), "mixed",
            {"atmospheric_carbon_kg": 12, "ocean_carbon_kg": 50})


def test_step_reuses_ledger_and_rejects_coarse_exchange():
    transfer = {"from": "mantle", "to": "mixed", "element": "C",
                "rate_kg_s": 4/YEAR_S, "source": "analytic test"}
    result = advance_carbon(inventory(), age=1, end=2, ocean="mixed",
                            transfers=[transfer], max_mobile_change_fraction=0.1)
    assert result["inventory_kg"]["mixed"]["C"] == pytest.approx(34)
    assert result["closure_kg"]["C"] == pytest.approx(0)
    with pytest.raises(ValueError, match="step bound"):
        advance_carbon(inventory(), age=1, end=2, ocean="mixed",
                       transfers=[transfer], max_mobile_change_fraction=0.05)


def test_adaptive_step_bounds_gross_exchange_and_depletion():
    from irrimphysics.engines.carbon_feedback import bounded_step
    t = {"from": "mantle", "to": "mixed", "element": "C", "rate_kg_s": 10/YEAR_S}
    end = bounded_step(inventory(), "mixed", [t], age=1, stop=10, max_step_yr=4,
                       min_step_yr=0.01, max_mobile_change_fraction=0.1)
    assert end == pytest.approx(1.5)
    t["from"] = "atmosphere"
    t["to"] = "space"
    assert bounded_step(inventory(), "mixed", [t], age=1, stop=10, max_step_yr=4,
                        min_step_yr=0.01, max_mobile_change_fraction=0.1) == pytest.approx(1.2)
    with pytest.raises(ValueError, match="minimum resolution"):
        bounded_step(inventory(), "mixed", [t], age=1, stop=10, max_step_yr=4,
                     min_step_yr=0.5, max_mobile_change_fraction=0.1)


def test_adaptive_stellar_interpolation_preserves_orbital_invariant():
    from irrimphysics.physics.stellar import StellarState, sample_stellar_state
    states = [StellarState(1, 1, 1, 1, 5772, 6, 1/36),
              StellarState(3, 0.5, 2, 4, 5772, 12, 4/144)]
    state = sample_stellar_state(states, 2)
    assert state.mass_solar == 0.75
    assert state.semimajor_axis_au == 8
    assert state.irradiance_earth == pytest.approx(2.5/64)
    with pytest.raises(ValueError, match="outside"):
        sample_stellar_state(states, 4)
