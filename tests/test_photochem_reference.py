import numpy as np
import pytest

from irrimphysics.engines.photochem_reference import SPECIES, summarize_atmosphere, validate_column


def test_valid_column():
    z, p, t, k = validate_column([0, 10], [1, 0.1], [280, 200], [100, 200])
    assert p.tolist() == [1, 0.1]


@pytest.mark.parametrize("pressure,eddy", [([1, 2], [100, 200]), ([1, 0], [100, 200]),
                                            ([1, 0.1], [100, float('nan')])])
def test_invalid_column(pressure, eddy):
    with pytest.raises(ValueError):
        validate_column([0, 10], pressure, [280, 200], eddy)


def test_gas_profiles():
    profile = {"pressure": [1e6, 1e5], "temp": [280, 200], "alt": [0, 1e6],
               **{name: [1e-4, 2e-4] for name in SPECIES}}
    result = summarize_atmosphere(profile, 10)
    assert result["pressure_bar"] == [1, 0.1]
    assert result["gases"]["O3"]["peak_pressure_bar"] == 0.1
    profile["O3"] = [0.1, 1.1]
    with pytest.raises(ValueError, match="O3"):
        summarize_atmosphere(profile, 10)
