import pytest

from irrimphysics.engines.volcanism import elemental_fluxes, expand_volcanism, volcanic_transfers


def test_elemental_conversion():
    result = elemental_fluxes([1, 1, 1, 1, 1])
    assert result == pytest.approx({"H": 0.008064, "C": 0.036033, "O": 0.063996})
    assert elemental_fluxes([0] * 5) == {"H": 0, "C": 0, "O": 0}


@pytest.mark.parametrize("gas", [[1, 2], [1, 1, 1, 1, -1], [1, 1, 1, 1, float("nan")]])
def test_invalid_gas(gas):
    with pytest.raises(ValueError):
        elemental_fluxes(gas)


def test_no_volcanism_does_not_require_native_engine():
    problem = {"intervals": [{"end_age_yr": 1, "transfers": []}]}
    expanded, diagnostics = expand_volcanism(problem)
    assert expanded == problem and expanded is not problem
    assert diagnostics == []


def test_native_reference():
    pytest.importorskip("VolcGases")
    event = {"temperature_k": 1473, "pressure_bar": 1,
             "oxygen_fugacity_bar": 10**(-25738/1473 + 9),
             "co2_mass_fraction": 0.001, "h2o_mass_fraction": 0.001,
             "magma_kg_s": 1, "from": "mantle", "to": "atmosphere",
             "source": "Upstream README reference conditions"}
    result = volcanic_transfers(event)
    assert sum(result["gas_mol_s"].values()) > 0
    assert sum(result["element_kg_s"].values()) > 0
    assert len(result["transfers"]) == 3
