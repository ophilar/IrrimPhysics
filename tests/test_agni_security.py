import stat
import tomllib
import zipfile
from pathlib import Path

import pytest

from irrimphysics.agni import write_agni_state
from irrimphysics.config import load_scenario
from scripts.agni_data import safe_relative, unpack, validate_url


@pytest.mark.parametrize("name", ["../outside", "/absolute", "a/../../outside", "a\\b", "C:/outside", "a//b"])
def test_unsafe_data_paths(name):
    with pytest.raises(ValueError):
        safe_relative(name)


@pytest.mark.parametrize("url", ["http://zenodo.org/file", "https://evil.example/file",
                                "https://zenodo.org:8080/file", "https://user@zenodo.org/file",
                                "file:///etc/passwd"])
def test_unsafe_data_urls(url):
    with pytest.raises(ValueError):
        validate_url(url)


def test_zip_traversal_and_symlinks(tmp_path):
    archive = tmp_path / "bad.zip"
    destination = tmp_path / "stage"
    destination.mkdir()
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("../outside", "data")
    with pytest.raises(ValueError):
        unpack(archive, destination)
    assert not (tmp_path / "outside").exists()
    link = zipfile.ZipInfo("link")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr(link, "../outside")
    with pytest.raises(ValueError):
        unpack(archive, destination)


def test_agni_config_escapes_native_toml(tmp_path):
    cfg = load_scenario(Path(__file__).resolve().parents[1] / "scenarios/aethel/physical.yaml")
    epoch = {"kind": 'test"\\n[files]', "irradiance_earth": 1., "effective_temperature_k": 5772.}
    path = write_agni_state(cfg, epoch, tmp_path / "test.toml",
        output_directory=tmp_path / 'a"b', q_int=0., vmr={"N2": 1.},
        surface_pressure_bar=1., initial_temperature_k=300.)
    content = tomllib.loads(path.read_text())
    assert content["title"] == f"{cfg.name} {epoch['kind']}"
    assert content["files"]["output_dir"] == str((tmp_path / 'a"b').resolve())
    assert content["composition"]["vmr_dict"] == {"N2": 1.}
