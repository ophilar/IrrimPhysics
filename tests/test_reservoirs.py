import pytest

from irrimphysics.constants import YEAR_S
from irrimphysics.physics.reservoirs import evolve_reservoirs


def transfer(origin, destination, mass, element="N"):
    return {"from": origin, "to": destination, "element": element,
            "rate_kg_s": mass / YEAR_S, "source": "analytical test"}


def problem(transfers):
    return {"initial_age_yr": 0,
            "initial_kg": {"atmosphere": {"N": 10, "O": 5},
                           "interior": {"N": 20, "O": 0}, "space": {"N": 0, "O": 0}},
            "intervals": [{"end_age_yr": 1, "transfers": transfers}]}


def test_simultaneous_replenishment_and_escape():
    result = evolve_reservoirs(problem([transfer("interior", "atmosphere", 4),
                                        transfer("atmosphere", "space", 12),
                                        transfer("atmosphere", "space", 2, "O")]))
    final = result["history"][-1]
    assert final["inventory_kg"]["atmosphere"] == pytest.approx({"N": 2, "O": 3})
    assert final["inventory_kg"]["interior"]["N"] == pytest.approx(16)
    assert final["inventory_kg"]["space"]["N"] == pytest.approx(12)
    assert final["closure_kg"] == pytest.approx({"N": 0, "O": 0})
    assert result["history"][0]["inventory_kg"]["atmosphere"]["N"] == 10


def test_no_silent_depletion_or_reverse_escape():
    with pytest.raises(ValueError, match="exhausted"):
        evolve_reservoirs(problem([transfer("atmosphere", "space", 11)]))
    with pytest.raises(ValueError, match="Invalid elemental transfer"):
        evolve_reservoirs(problem([transfer("space", "atmosphere", 1)]))


def test_missing_element_and_unordered_interval():
    data = problem([])
    del data["initial_kg"]["space"]["O"]
    with pytest.raises(ValueError, match="every tracked element"):
        evolve_reservoirs(data)
    data = problem([])
    data["intervals"][0]["end_age_yr"] = 0
    with pytest.raises(ValueError, match="strictly increase"):
        evolve_reservoirs(data)


def test_tiny_transfers_accumulate_across_large_inventory_epochs():
    data={"initial_age_yr":0,"initial_kg":{"atmosphere":{"N":1e16},"space":{"N":0}},
          "intervals":[{"end_age_yr":i+1,"transfers":[transfer("atmosphere","space",.25)]}
                       for i in range(16)]}
    result=evolve_reservoirs(data)
    final=result["history"][-1]
    assert final["inventory_kg"]["atmosphere"]["N"]==1e16-4
    assert final["inventory_kg"]["space"]["N"]==pytest.approx(4)
    assert final["closure_kg"]["N"]==0
    assert abs(final["rounded_inventory_residual_kg"]["N"])<1e-12
