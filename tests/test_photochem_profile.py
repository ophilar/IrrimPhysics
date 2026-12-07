import numpy as np
import pytest

from irrimphysics.engines.photochem_profile import reconcile_fixed_pressures, solved_profile


def test_reconcile_fixed_pressures():
    settings = {"boundary-conditions": [
        {"name":"N2","lower-boundary":{"type":"press","press":1}},
        {"name":"CO2","lower-boundary":{"type":"press","press":1}}]}
    reconcile_fixed_pressures(settings, {"N2":0.9,"CO2":0.1}, 3e6)
    assert settings["boundary-conditions"][0]["lower-boundary"]["press"] == pytest.approx(2.7e6)
    with pytest.raises(ValueError, match="unique fixed-pressure"):
        reconcile_fixed_pressures(settings, {"N2":0.8,"CO2":0.1,"O2":0.1},3e6)


def inputs():
    return dict(solved={"pressure":[2.8e6,1e5],"alt":[1000,2000],
                        "temp":[290,250],"N2":[.9,.8],"CO2":[.1,.2]},
                gases=["N2","CO2"],eddy_cm2_s=[1e5,2e5],bottom_cm=0,
                radius_m=4e6,surface_pressure_bar=3,expected_pressure_pa=3e5,
                expected_temperature_k=290,expected_vmr={"N2":.9,"CO2":.1},
                tolerances={"pressure_relative":1e-4,"temperature_k":1,"vmr_absolute":1e-3})


def test_solved_column_si_conversion_and_anchor():
    profile, residuals = solved_profile(**inputs())
    assert profile["pressure_pa"].tolist() == [3e5,2.8e5,1e4]
    assert profile["radius_m"].tolist() == [4e6,4e6+10,4e6+20]
    assert profile["kzz_m2_s"].tolist() == [10,10,20]
    assert max(residuals.values()) == 0


def test_reject_boundary_mismatch_and_incomplete_composition():
    args = inputs()
    args["surface_pressure_bar"] = 2.9
    with pytest.raises(ValueError,match="differs"):
        solved_profile(**args)
    args = inputs()
    args["solved"]["N2"] = [.8,.8]
    with pytest.raises(ValueError,match="incomplete"):
        solved_profile(**args)
