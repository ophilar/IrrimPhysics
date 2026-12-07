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
