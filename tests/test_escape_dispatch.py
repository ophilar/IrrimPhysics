import pytest

from irrimphysics.engines.escape_dispatch import check_elemental_rates, read_profile


HEADER = "pressure_pa,radius_m,temperature_k,kzz_m2_s,vmr_N2,vmr_O2\n"
ROWS = "300000,4200000,280,300,0.9,0.1\n10000,4300000,250,400,0.8,0.2\n0.1,4400000,800,500,0.7,0.3\n"


def test_read_complete_profile(tmp_path):
    path = tmp_path / "profile.csv"
    path.write_text(HEADER + ROWS)
    profile, vmr = read_profile(path)
    assert profile["p"].tolist() == [300000, 10000, 0.1]
    assert vmr["N2"].tolist() == [0.9, 0.8, 0.7]


@pytest.mark.parametrize("rows", [ROWS.replace("0.7,0.3", "0.7,0.2"),
                                    ROWS.replace("4400000", "4200000"),
                                    ROWS.replace("800,500", "800,-500")])
def test_reject_incomplete_or_invalid_profile(tmp_path, rows):
    path = tmp_path / "profile.csv"
    path.write_text(HEADER + rows)
    with pytest.raises(ValueError):
        read_profile(path)


def test_elemental_closure():
    assert check_elemental_rates(10, {"N": 8, "O": 2}) == 0
    assert check_elemental_rates(0, {"N": 0}) == 0
    with pytest.raises(ValueError, match="close"):
        check_elemental_rates(10, {"N": 8, "O": 1})
    with pytest.raises(ValueError):
        check_elemental_rates(10, {"N": 11, "O": -1})


def test_sub_ulp_escape_residual_is_reported():
    assert check_elemental_rates(1e16,{"N":1e16,"O":1.})==1.
