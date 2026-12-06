import numpy as np
import pytest

from irrimphysics.engines.photochem_epoch import particle_profiles, read_spectrum


def test_native_spectrum(tmp_path):
    p = tmp_path / "spectrum.txt"
    p.write_text("Wavelength(nm) SolarFlux(mW/m^2/nm)\n1 0.1\n100 20\n")
    wavelength, flux = read_spectrum(p)
    assert wavelength.tolist() == [1, 100]
    assert flux.tolist() == [0.1, 20]


@pytest.mark.parametrize("rows", ["1 0.1\n1 0.2\n", "1 -1\n2 0.2\n", "1 0\n2 0\n", "1 2 3\n2 3 4\n"])
def test_invalid_spectrum(tmp_path, rows):
    p = tmp_path / "spectrum.txt"
    p.write_text("Wavelength(nm) SolarFlux(mW/m^2/nm)\n" + rows)
    with pytest.raises(ValueError):
        read_spectrum(p)


def test_wrong_spectrum_units(tmp_path):
    p = tmp_path / "spectrum.txt"
    p.write_text("Angstrom flux\n1 1\n2 2\n")
    with pytest.raises(ValueError, match="units"):
        read_spectrum(p)


def test_explicit_particle_radii():
    profiles = particle_profiles({"H2Oaer": 1e-3}, ["H2Oaer"], 3)
    np.testing.assert_equal(profiles["H2Oaer"], [1e-3] * 3)
    with pytest.raises(ValueError):
        particle_profiles({}, ["H2Oaer"], 3)
    with pytest.raises(ValueError):
        particle_profiles({"H2Oaer": 0}, ["H2Oaer"], 3)
