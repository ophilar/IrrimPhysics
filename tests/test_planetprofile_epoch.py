import pytest

from irrimphysics.engines.planetprofile_epoch import compare_targets, sample_history


def test_interpolate_native_history():
    assert sample_history([1, 3], [0.1, 0.3], 2) == pytest.approx(0.2)
    assert sample_history([1, 3], [0.1, 0.3], 3) == 0.3


@pytest.mark.parametrize("ages,values,epoch", [
    ([1, 3], [0.1, 0.3], 0),
    ([1, 3], [0.1, 0.3], 4),
    ([1, 1], [0.1, 0.3], 1),
    ([1, 3], [0.1, float("nan")], 2),
    ([1, 3], [0.1], 1),
])
def test_invalid_or_unsupported_epoch_rejected(ages, values, epoch):
    with pytest.raises(ValueError):
        sample_history(ages, values, epoch)


def test_residual_uses_calculated_mass_and_preserves_zero_target():
    actual = {"M_kg": 100, "Mtot_kg": 99, "qSurf_Wm2": 0.2}
    result = compare_targets({"M_kg": 100, "qSurf_Wm2": 0.0}, actual)
    assert result["M_kg"]["residual"] == -1
    assert result["M_kg"]["relative_residual"] == -0.01
    assert result["qSurf_Wm2"]["residual"] == 0.2
    assert result["qSurf_Wm2"]["relative_residual"] is None
