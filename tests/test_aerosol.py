import json
import pytest
from irrimphysics.engines.aerosol import evaluate_column
from irrimphysics.provenance import file_provenance


def test_column_mass_and_optical_depth(tmp_path):
    spec = tmp_path / "spectrum"
    spec.write_text("selected spectrum")
    optics = tmp_path / "bands.json"
    data = {"schema": "dustphysics.socrates-bands.v1",
            "spectrum_sha256": file_provenance(spec)["sha256"], "weighting": "uniform",
            "bands": [{"band": 1, "wavelength_min_m": 1e-6, "wavelength_max_m": 2e-6,
                       "absorption_m2_kg": 20, "scattering_m2_kg": 80, "asymmetry": .6}]}
    optics.write_text(json.dumps(data))
    column = tmp_path / "column.json"
    column.write_text(json.dumps([{"air_column_kg_m2": 100, "aerosol_mass_mixing_ratio_kg_kg": .001},
                                  {"air_column_kg_m2": 50, "aerosol_mass_mixing_ratio_kg_kg": 0}]))
    output = tmp_path / "result.json"
    result = evaluate_column(optics, spec, column, output)
    band = result["layers"][0]["bands"][0]
    assert band["tau_extinction"] == pytest.approx(10)
    assert band["single_scattering_albedo"] == pytest.approx(.8)
    assert result["layers"][1]["bands"][0]["tau_extinction"] == 0
    with pytest.raises(FileExistsError):
        evaluate_column(optics, spec, column, output)
    spec.write_text("different spectrum")
    with pytest.raises(ValueError, match="does not match"):
        evaluate_column(optics, spec, column, tmp_path / "other.json")
