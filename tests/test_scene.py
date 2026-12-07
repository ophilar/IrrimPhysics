import json
from pathlib import Path
import pytest
from irrimphysics.constants import R_EARTH
from irrimphysics.config import load_scenario
from irrimphysics.engines.scene import export_planet_scene


def test_scene_binds_scenario_and_explicit_optics(tmp_path):
    scenario=Path(__file__).resolve().parents[1]/"scenarios/aethel/physical.yaml"
    epoch=tmp_path/"epoch.json"
    epoch.write_text('{"kind":"test"}')
    physical=tmp_path/"native-input.txt"
    physical.write_text("Synthetic fixture only")
    optics=tmp_path/"optics.json"
    optics.write_text(json.dumps({"schema":"dustphysics.aerosol-optics.v1",
                                  "spectral":[{"wavelength_m":5e-7}]}))
    profile=tmp_path/"profile.json"
    profile.write_text(json.dumps({"outer_altitude_m":1000.,
        "particle_density_kg_m3":[0.],"spectral":[{"wavelength_m":5e-7}],
        "stellar_direction":[0.,0.,-1.],"camera":{},"angular":{},
        "sources":{"test":"native-input.txt"}}))
    out=tmp_path/"scene.json"
    report=export_planet_scene(scenario,epoch,profile,optics,out)
    assert report["radius_m"]==load_scenario(scenario).planet.radius_earth*R_EARTH
    assert report["outer_radius_m"]==report["radius_m"]+1000.
    assert report["optics_sha256"]==report["provenance"]["inputs"]["optics"]["sha256"]
    assert report["provenance"]["physical_sources"]["test"]["path"]==str(physical)
    with pytest.raises(FileExistsError):
        export_planet_scene(scenario,epoch,profile,optics,out)


def test_conservative_radial_remap():
    import numpy as np
    from irrimphysics.engines.scene import conservative_radial_field
    native=[0.,1.,4.]
    values=[4.,2.]
    mapped,error=conservative_radial_field(native,values,[0.,2.,4.])
    np.testing.assert_allclose(mapped,[3.,2.])
    assert np.dot(mapped,[2.,2.])==10.
    assert error==pytest.approx(.1)
    exact,error=conservative_radial_field(native,values,[0.,1.,2.,3.,4.])
    np.testing.assert_allclose(exact,[4.,2.,2.,2.])
    assert error==0.


@pytest.mark.parametrize("reverse", [False, True])
def test_native_agni_render_profile(tmp_path, reverse):
    import numpy as np
    netCDF4=pytest.importorskip("netCDF4")
    from irrimphysics.engines.scene import native_agni_profile
    from irrimphysics.provenance import file_provenance
    native=tmp_path/"atm.nc"
    radius=6_371_000.
    def ordered(values):
        return values[::-1] if reverse else values
    with netCDF4.Dataset(native,"w") as ds:
        for name,size in (("naeros",1),("nchars",8),("nbands",1),("nlev_c",2),("nlev_l",3)):
            ds.createDimension(name,size)
        for name in ("solved","converged"):
            ds.createVariable(name,"S1",()).assignValue(b"y")
        for name,label in (("aerosols","dust"),("aer_method","mon")):
            ds.createVariable(name,"S1",("nchars","naeros"))[:]=np.array(list(label.ljust(8)),dtype="S1")[:,None]
        ds.createVariable("rl","f8",("nlev_l",))[:]=radius+np.asarray(ordered([0.,1.,4.]))
        ds.createVariable("r","f8",("nlev_c",))[:]=radius+np.asarray(ordered([.5,2.]))
        ds.createVariable("density","f8",("nlev_c",))[:]=ordered([2.,1.])
        ds.createVariable("aer_mmr","f8",("naeros","nlev_c"))[:]=[ordered([.002,.001])]
        for name in ("aer_kabs","aer_ksca","aer_asym"):
            ds.createVariable(name,"f8",("naeros","nbands"))[:]=[[.1]]
    state={"agni_sha256":file_provenance(native)["sha256"],"stellar_direction":[0.,0.,-1.],
           "camera":{},"angular":{},"sources":{"gas":"explicit fixture"},
           "spectral":[{"gas_absorption_m_inv":ordered([4.,2.]),
                        "rayleigh_scattering_m_inv":ordered([0.,0.])}]}
    profile,evidence=native_agni_profile(state,native,radius=radius,
                          radial_cells=4,max_radial_error=1e-12)
    np.testing.assert_allclose(profile["particle_density_kg_m3"],[.004,.001,.001,.001])
    np.testing.assert_allclose(profile["spectral"][0]["gas_absorption_m_inv"],[4.,2.,2.,2.])
    assert evidence["native_radius_edges_m"]==[radius,radius+1,radius+4]
    assert evidence["native_layer_order_reversed"] is reverse
    with pytest.raises(ValueError,match="exceeds budget"):
        native_agni_profile(state,native,radius=radius,radial_cells=2,max_radial_error=.01)
