from pathlib import Path

import pytest

from irrimphysics.engines.planetprofile import inspect_profile


def profile(path: Path, **overrides):
    header = {"PlanetProfile version": "3.1.5", "R_m": 1560800,
              "M_kg": 4.8e22, "Mtot_kg": 4.8e22, "Cmeasured": 0.346,
              "CuncertaintyLower": 0.005, "CuncertaintyUpper": 0.005,
              "CMR2mean": 0.347, "zb_km": 30, "D_km": 100,
              "MH2O_kg": 3e21, "Mocean_kg": 2e21,
              "Psurf_MPa": 0, "Tsurf_K": 110, "qSurf_Wm2": 0.05, **overrides}
    path.write_text("Europa\n  nHeadLines = " + str(len(header) + 3) + "\n"
                    + "".join(f"  {k} = {v}\n" for k, v in header.items())
                    + "P (MPa) T (K) r (m) phase ID\n0 110 1560800 1\n")


def test_native_summary_and_input_constraint(tmp_path):
    path = tmp_path / "profile.txt"
    profile(path)
    result = inspect_profile(path)
    assert result["engine_version"] == "3.1.5"
    assert result["relative_mass_residual"] == 0
    assert result["within_input_moi_interval"]
    profile(path, CMR2mean=0.36)
    assert not inspect_profile(path)["within_input_moi_interval"]


@pytest.mark.parametrize("overrides", [{"D_km": -1}, {"D_km": 2000}, {"Mtot_kg": "nan"}])
def test_invalid_profile_rejected(tmp_path, overrides):
    path = tmp_path / "profile.txt"
    profile(path, **overrides)
    with pytest.raises(ValueError):
        inspect_profile(path)
