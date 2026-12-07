import pytest

from irrimphysics.engines.climate_history import carbon_history, prepare_epoch_states


def ledger():
    return {"initial_element_totals_kg": {"C": 100}, "history": [
        {"age_yr": 1, "inventory_kg": {"atmosphere": {"C": 10}, "mixed": {"C": 20},
                                      "mantle": {"C": 70}, "space": {"C": 0}}},
        {"age_yr": 3, "inventory_kg": {"atmosphere": {"C": 20}, "mixed": {"C": 40},
                                      "mantle": {"C": 30}, "space": {"C": 10}}}]}


def plan():
    return {"mixed_ocean_reservoir": "mixed", "epochs": [
        {"epoch_index": 0, "state": {"temperature_k": 285}},
        {"epoch_index": 1, "state": {"temperature_k": 290}}]}


def test_mobile_carbon_is_derived_from_conserved_history():
    cases = prepare_epoch_states([{"age_yr": 2}, {"age_yr": 3}], ledger(), plan())
    assert cases[0]["ledger_carbon_kg"] == {"atmosphere": 15, "mixed": 30}
    assert cases[0]["state"]["mobile_carbon_kg"] == 45
    assert cases[1]["state"]["mobile_carbon_kg"] == 60


def test_reject_nonconserving_or_extrapolated_ledger():
    data = ledger()
    data["history"][-1]["inventory_kg"]["mixed"]["C"] = 41
    with pytest.raises(ValueError, match="does not conserve"):
        carbon_history(data, "mixed")
    with pytest.raises(ValueError, match="outside"):
        prepare_epoch_states([{"age_yr": 2}, {"age_yr": 4}], ledger(), plan())


def test_reject_duplicate_carbon_authority_or_epoch():
    p = plan()
    p["epochs"][0]["state"]["mobile_carbon_kg"] = 1
    with pytest.raises(ValueError, match="not supplied twice"):
        prepare_epoch_states([{"age_yr": 2}, {"age_yr": 3}], ledger(), p)
    with pytest.raises(ValueError, match="increasing"):
        prepare_epoch_states([{"age_yr": 2}, {"age_yr": 2}], ledger(), plan())
