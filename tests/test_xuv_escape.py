from types import SimpleNamespace

import numpy as np
import pytest

from irrimphysics.engines.xuv_escape import forcing_grid, load_xuv_history


def state(age, mass=1, orbit=6, irradiation=1):
    return SimpleNamespace(age_yr=age, mass_solar=mass, semimajor_axis_au=orbit,
                           irradiance_earth=irradiation)


def test_load_history(tmp_path):
    path = tmp_path / "xuv.csv"
    path.write_text("age_yr,luminosity_xuv_w\n1,1e20\n3,2e20\n")
    ages, luminosity = load_xuv_history(path)
    np.testing.assert_equal(ages, [1, 3])
    np.testing.assert_equal(luminosity, [1e20, 2e20])


@pytest.mark.parametrize("rows", ["1,1\n1,2\n", "1,-1\n2,1\n", "1,1\n2,nan\n"])
def test_invalid_history(tmp_path, rows):
    path = tmp_path / "xuv.csv"
    path.write_text("age_yr,luminosity_xuv_w\n" + rows)
    with pytest.raises(ValueError):
        load_xuv_history(path)


def test_merge_grid_and_duplicate_stellar_age():
    grid, mass, orbit, flux = forcing_grid([state(1), state(2), state(2, orbit=7), state(3)],
                                         np.array([1.5, 2.5]), np.array([1e20, 1e20]))
    np.testing.assert_equal(grid, [1.5, 2, 2.5])
    assert orbit[1] > orbit[0]
    assert flux[1] < flux[0]


def test_forcing_rejects_extrapolation_and_excess_xuv():
    stellar = [state(1), state(3)]
    with pytest.raises(ValueError, match="inside"):
        forcing_grid(stellar, np.array([0, 2]), np.array([1e20, 1e20]))
    with pytest.raises(ValueError, match="bolometric"):
        forcing_grid(stellar, np.array([1, 2]), np.array([1e30, 1e30]))
