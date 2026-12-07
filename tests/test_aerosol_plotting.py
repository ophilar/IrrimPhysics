"""Rendering tests use explicit synthetic fixtures, never scientific acceptance data."""
import json
import pytest

pytest.importorskip("matplotlib").use("Agg")
import numpy as np
from irrimphysics.plotting import plot_aerosol_report, plot_exoplasim_field


def test_spectral_and_column_rendering(tmp_path):
    source = tmp_path / "report.json"
    source.write_text(json.dumps({"schema": "dustphysics.aerosol-optics.v1",
        "spectral": [{"wavelength_m": w, "absorption_m2_kg": 1.,
                      "scattering_m2_kg": 2., "asymmetry": .5} for w in (1e-7,1e-6)]}))
    output = tmp_path / "optics.png"
    plot_aerosol_report(source, output)
    assert output.read_bytes().startswith(b"\x89PNG")
    with pytest.raises(FileExistsError):
        plot_aerosol_report(source, output)
    source.write_text(json.dumps({"schema": "irrimphysics.aerosol-column.v1",
        "layers": [{"aerosol_column_kg_m2": 0., "bands": [{"band": 1, "tau_extinction": 0.}]}]}))
    assert plot_aerosol_report(source, tmp_path/"column.png").stat().st_size > 0


def test_native_field_rendering(tmp_path):
    source = tmp_path/"native.npz"
    np.savez(source, lon=[0.,90.,180.,270.], lat=[45.,-45.], time=[0.],
             ts=np.full((1,2,4), 280.), mmr=np.full((1,2,2,4), 1e-6))
    assert plot_exoplasim_field(source,tmp_path/"temperature.png",variable="ts",time_index=0).stat().st_size>0
    assert plot_exoplasim_field(source,tmp_path/"aerosol.png",variable="mmr",time_index=0,level_index=1).stat().st_size>0
    with pytest.raises(ValueError,match="explicit valid level"):
        plot_exoplasim_field(source,tmp_path/"bad.png",variable="mmr",time_index=0)
