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


def test_agni_native_bundle_and_configuration(tmp_path):
    import tomllib
    from pathlib import Path
    from irrimphysics.agni import write_agni_state
    from irrimphysics.config import load_scenario
    from irrimphysics.engines.aerosol import stage_agni_aerosol
    spec = tmp_path / "spectrum.sf"
    spec.write_text("test spectral data")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    mon = bundle / "dust.mon"
    mon.write_text("test payload")
    (bundle / "bands.json").write_text(json.dumps({
        "schema": "dustphysics.socrates-bands.v1",
        "agni_reference_density_kg_m3": 1000,
        "spectrum_sha256": file_provenance(spec)["sha256"],
        "agni_mon_sha256": file_provenance(mon)["sha256"]}))
    stage_agni_aerosol(bundle, spec, tmp_path / "stage")
    assert (tmp_path / "stage/dust.mon").read_bytes() == mon.read_bytes()
    mon.write_text("modified")
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        stage_agni_aerosol(bundle, spec, tmp_path / "bad")
    cfg = load_scenario(Path(__file__).resolve().parents[1] / "scenarios/aethel/physical.yaml")
    epoch = {"kind": "test", "irradiance_earth": 1., "effective_temperature_k": 5772.}
    path = write_agni_state(cfg, epoch, tmp_path / "test.toml", output_directory=tmp_path / "native",
        q_int=0., vmr={"N2": 1.}, surface_pressure_bar=1., initial_temperature_k=300., aerosol_mmr=.001)
    native = tomllib.loads(path.read_text())
    assert native["physics"]["aerosol"] is True
    assert native["composition"]["aerosols"]["dust"] == {"method": "mon", "mmr": .001}


def test_exoplasim_native_contract(tmp_path):
    from irrimphysics.engines.aerosol import stage_exoplasim_aerosol
    star = tmp_path / "star.dat"
    hr = tmp_path / "star_hr.dat"
    for p in (star, hr):
        p.write_text("Wavelength Flux\n1 1\n")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    constants = [1., .5, .02, .6, 2., 1., .03, .7]
    source = bundle / "dustphysics.dat"
    source.write_text("Constants\n"+"\n".join(map(str, constants))+"\n")
    manifest = {"schema": "dustphysics.exoplasim-aerosol.v1", "radius_m": 1e-6,
        "density_kg_m3": 2650, "constants": constants, "bands_um": [[.3,.75],[.75,14.]],
        "star_sha256": file_provenance(star)["sha256"],
        "star_hr_sha256": file_provenance(hr)["sha256"],
        "constants_sha256": file_provenance(source)["sha256"]}
    (bundle / "manifest.json").write_text(json.dumps(manifest))
    directory = tmp_path / "work"
    directory.mkdir()
    plan = {"bundle": bundle, "star": star, "mmr": 1e-6, "bulk": "N2", "timestep_minutes": 15.}
    options, _ = stage_exoplasim_aerosol(plan, directory)
    assert options["aerosol"] and options["aerorad"] and options["asource"] == 1
    assert options["apart"] == manifest["radius_m"]
    assert (directory / "dustphysics.dat").read_bytes() == source.read_bytes()
    control = tmp_path / "control"
    control.mkdir()
    clear, _ = stage_exoplasim_aerosol({**plan, "mmr": 0.}, control)
    assert not clear["aerosol"] and not clear["aerorad"] and clear["aerofile"] is None
    assert clear["timestep"] == options["timestep"]
    assert (control / "duststar_hr.dat").read_bytes() == (directory / "duststar_hr.dat").read_bytes()
    hr.write_text("altered")
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        stage_exoplasim_aerosol(plan, directory)


def test_native_agni_evidence_identifies_exact_dust_species(tmp_path):
    netCDF4 = pytest.importorskip("netCDF4")
    import numpy as np
    from irrimphysics.engines.aerosol import read_agni_dust
    path = tmp_path / "atm.nc"
    with netCDF4.Dataset(path, "w") as ds:
        for name, size in (("naeros", 2), ("nchars", 8), ("nbands", 2), ("nlev_c", 3)):
            ds.createDimension(name, size)
        for name, labels in (("aerosols", ("soot", "dust")), ("aer_method", ("mie", "mon"))):
            var = ds.createVariable(name, "S1", ("nchars", "naeros"))
            var[:] = np.array([list(s.ljust(8)) for s in labels], dtype="S1").T
        ds.createVariable("aer_mmr", "f8", ("nlev_c", "naeros"))[:] = [[.001, .002]] * 3
        for name in ("aer_kabs", "aer_ksca", "aer_asym"):
            ds.createVariable(name, "f8", ("naeros", "nbands"))[:] = [[.1, .2], [.3, .4]]
    evidence = read_agni_dust(path, .002)
    assert evidence["aer_mmr"].tolist() == [.002] * 3
    assert evidence["aer_kabs"].tolist() == [.3, .4]
    with pytest.raises(RuntimeError, match="mass mixing ratio differs"):
        read_agni_dust(path, .001)


def test_paired_exoplasim_comparison_requires_balance_and_identical_inputs():
    from copy import deepcopy
    from irrimphysics.climate import compare_aerosol_epochs
    inputs = {k: {"sha256": "a"*64} for k in ("manifest", "constants", "star", "star_hr")}
    clear = {"epoch": {"kind": "test"}, "balanced": True, "surface_temperature_k_final": 300.,
             "aerosol": {**inputs, "source_mmr": 0.}}
    dusty = deepcopy(clear)
    dusty["aerosol"]["source_mmr"] = .001
    dusty["surface_temperature_k_final"] = 297.
    assert compare_aerosol_epochs(clear, dusty)["final_year_temperature_difference_k"] == -3.
    dusty["balanced"] = False
    assert compare_aerosol_epochs(clear, dusty)["final_year_temperature_difference_k"] is None
    dusty["aerosol"]["star"]["sha256"] = "b"*64
    with pytest.raises(ValueError, match="inputs differ"):
        compare_aerosol_epochs(clear, dusty)
