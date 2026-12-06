import pytest

from irrimphysics.engines.proteus import inspect_earth_result


HEADER = (
    "Time\tPhi_global\tM_planet\tR_int\tT_magma\tP_surf\t"
    "E_residual_cons_frac\tE_core_residual_frac\tsolver_residual_J\t"
    "H_kg_total\tC_kg_total\tM_vol_initial\tesc_kg_cumulative\tM_desiccated\n"
)
INITIAL = "0\t1\t5.97e24\t6.37e6\t3000\t100\t0\t0\t0\t100\t200\t300\t0\t0\n"
INTERMEDIATE = "500\t0.5\t5.97e24\t6.37e6\t2000\t100\t-0.03\t0.01\t2\t80\t190\t300\t30\t0\n"
FINAL = "1000\t0.04\t5.97e24\t6.37e6\t1600\t100\t0.01\t-0.02\t1\t75\t150\t300\t70\t5\n"


def test_reference_requires_solidification_and_time_progress(tmp_path):
    (tmp_path / "status").write_text("10\nCompleted: mantle solidified\n")
    (tmp_path / "runtime_helpfile.csv").write_text(HEADER + INITIAL + INTERMEDIATE + FINAL)
    result = inspect_earth_result(tmp_path, melt_threshold=0.05)
    assert result["solidification_criterion_met"]
    assert result["native_energy_ledger"]["peak_absolute"] == {
        "E_residual_cons_frac": 0.03,
        "E_core_residual_frac": 0.02,
        "solver_residual_J": 2.0,
    }
    assert result["volatile_inventory"]["hydrogen_retention_fraction"] == 0.75
    assert result["volatile_inventory"]["carbon_retention_fraction"] == 0.75
    assert result["volatile_inventory"]["escaped_kg"] == 70
    assert result["volatile_inventory"]["removed_at_desiccation_kg"] == 5
    (tmp_path / "status").write_text("11\nCompleted: maximum clock runtime\n")
    assert not inspect_earth_result(tmp_path, melt_threshold=0.05)["solidification_criterion_met"]
    with pytest.raises(ValueError):
        inspect_earth_result(tmp_path, melt_threshold=0)


@pytest.mark.parametrize(("last_row", "message"), [
    (FINAL.replace("0.04", "nan"), "Non-finite"),
    (FINAL.replace("0.01", "nan"), "Non-finite"),
    (FINAL.replace("\t70\t5", "\t-70\t5"), "Invalid physical"),
    (FINAL.rsplit("\t", 1)[0] + "\n", "Malformed"),
])
def test_reference_rejects_invalid_physical_history(tmp_path, last_row, message):
    (tmp_path / "status").write_text("10\nCompleted: mantle solidified\n")
    (tmp_path / "runtime_helpfile.csv").write_text(HEADER + INITIAL + last_row)
    with pytest.raises(ValueError, match=message):
        inspect_earth_result(tmp_path, melt_threshold=0.05)


def test_reference_requires_native_ledgers(tmp_path):
    (tmp_path / "status").write_text("10\nCompleted: mantle solidified\n")
    (tmp_path / "runtime_helpfile.csv").write_text(
        "Time\tPhi_global\tM_planet\tR_int\tT_magma\tP_surf\n"
    )
    with pytest.raises(ValueError, match="ledger columns"):
        inspect_earth_result(tmp_path, melt_threshold=0.05)
