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
