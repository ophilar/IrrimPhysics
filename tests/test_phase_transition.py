import pytest

from irrimphysics.physics.phase_transition import accept_equilibrium


def inputs():
    initial = {"atmosphere": {"C": 3., "N": 8.}, "ocean": {"C": 5., "N": 1.},
               "rock": {"C": 2., "N": 0.}, "space": {"C": 1., "N": 1.}}
    candidate = {"atmosphere": {"C": 2., "N": 7.}, "ocean": {"C": 4., "N": 2.},
                 "rock": {"C": 4., "N": 0.}, "space": {"C": 1., "N": 1.}}
    return initial, candidate, {"C": 11., "N": 10.}


def test_conservative_redistribution():
    initial, candidate, totals = inputs()
    result = accept_equilibrium(initial, candidate, totals, participating={"atmosphere", "ocean", "rock"})
    assert result["closure_kg"] == {"C": 0, "N": 0}
    assert result["redistribution_kg"]["rock"]["C"] == 2
    assert initial["atmosphere"]["C"] == 3
    assert result["inventory_kg"] == candidate
    result["inventory_kg"]["rock"]["C"] = 0
    assert candidate["rock"]["C"] == 4


def test_reject_native_mass_drift():
    initial, candidate, totals = inputs()
    candidate["rock"]["C"] += 1e-7
    with pytest.raises(ValueError, match="authoritative elemental balance"):
        accept_equilibrium(initial, candidate, totals, participating={"atmosphere", "ocean", "rock"})


def test_reject_space_redistribution():
    initial, candidate, totals = inputs()
    candidate["space"]["C"] += 1
    candidate["rock"]["C"] -= 1
    with pytest.raises(ValueError, match="nonparticipating"):
        accept_equilibrium(initial, candidate, totals, participating={"atmosphere", "ocean", "rock"})


def test_reject_changed_element_basis():
    initial, candidate, totals = inputs()
    candidate["rock"]["O"] = 1
    with pytest.raises(ValueError, match="Invalid elemental inventory"):
        accept_equilibrium(initial, candidate, totals, participating={"atmosphere", "ocean", "rock"})


def test_sub_ulp_equilibrium_residual_is_reported():
    inventory={"atmosphere":{"C":1e16},"ocean":{"C":0.},"space":{"C":0.}}
    candidate={**inventory,"ocean":{"C":1.}}
    result=accept_equilibrium(inventory,candidate,{"C":1e16},participating={"atmosphere","ocean"})
    assert result["closure_kg"]["C"]==1.
