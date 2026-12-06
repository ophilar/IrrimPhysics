import pytest

from irrimphysics.engines.proteus import inspect_earth_result


def test_reference_requires_solidification_and_time_progress(tmp_path):
    (tmp_path / "status").write_text("10 Completed: mantle solidified")
    (tmp_path / "runtime_helpfile.csv").write_text(
        "Time\tPhi_global\tM_planet\tR_int\tT_magma\tP_surf\n"
        "0\t1\t5.97e24\t6.37e6\t3000\t100\n"
        "1000\t0.04\t5.97e24\t6.37e6\t1600\t100\n"
    )
    assert inspect_earth_result(tmp_path, melt_threshold=0.05)["solidification_criterion_met"]
    (tmp_path / "status").write_text("11 Completed: maximum clock runtime")
    assert not inspect_earth_result(tmp_path, melt_threshold=0.05)["solidification_criterion_met"]
    with pytest.raises(ValueError):
        inspect_earth_result(tmp_path, melt_threshold=0)


def test_reference_rejects_invalid_physical_history(tmp_path):
    (tmp_path / "status").write_text("10 Completed: mantle solidified")
    (tmp_path / "runtime_helpfile.csv").write_text(
        "Time\tPhi_global\tM_planet\tR_int\tT_magma\tP_surf\n"
        "0\t1\t5.97e24\t6.37e6\t3000\t100\n"
        "1000\tnan\t5.97e24\t6.37e6\t1600\t100\n"
    )
    with pytest.raises(ValueError, match="Non-finite"):
        inspect_earth_result(tmp_path, melt_threshold=0.05)
