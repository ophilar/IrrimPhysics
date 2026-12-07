import numpy as np
import pytest
from irrimphysics.physics.stellar import sample_native_stellar_spectrum
from irrimphysics.constants import S0


def test_native_stellar_shape_epoch_scaling(tmp_path):
    source=tmp_path/"star.dat"
    source.write_text("Star spectrum at TOA. Created by AGNI.\n"
        "WAVELENGTH IRRADIANCE\n(m) (W/m3)\n*BEGIN_DATA\n"
        "1e-9 2\n5e-7 2\n5.01e-7 4\n1e-4 2\n*END\n ")
    waves=[5e-7,5.005e-7,5.01e-7]
    flux,ev=sample_native_stellar_spectrum(source,{"irradiance_earth":2.},waves,max_gap_nm=2.)
    expected_total=np.trapezoid([2.,2.,4.,2.],[1e-9,5e-7,5.01e-7,1e-4])
    np.testing.assert_allclose(flux,np.array([2.,3.,4.])*2*S0/expected_total)
    assert ev["epoch_instellation_w_m2"]==2*S0
    with pytest.raises(ValueError,match="gap"):
        sample_native_stellar_spectrum(source,{"irradiance_earth":2.},waves,max_gap_nm=.5)
    source.write_text(source.read_text().replace("1e-9 2","4e-7 2"))
    with pytest.raises(ValueError,match="full native"):
        sample_native_stellar_spectrum(source,{"irradiance_earth":2.},waves,max_gap_nm=2.)
