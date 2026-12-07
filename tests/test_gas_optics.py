import json
import numpy as np
import pytest
from irrimphysics.engines import gas_optics
from irrimphysics.provenance import file_provenance


def test_gas_provider_requires_exact_state_domain_and_data(tmp_path,monkeypatch):
    native=tmp_path/"atm.nc"
    native.write_bytes(b"synthetic native input")
    table=tmp_path/"table.dat"
    table.write_bytes(b"synthetic spectroscopy")
    monkeypatch.setattr(gas_optics,"native_thermophysical_state",
        lambda path:({"p":np.array([300000.,100000.]),"tmp":np.array([300.,250.])},
                     ["N2","O2"],np.array([[.92,.92],[.08,.08]])))
    waves=[500e-9,505e-9]
    data={"schema":"irrimphysics.monochromatic-gas-optics.v1",
          "native_sha256":file_provenance(native)["sha256"],
          "layer_order":"native file order","coefficient_units":"m^-1",
          "spectral_model":"monochromatic","extrapolated":False,
          "domain":{"pressure_pa":[100000.,300000.],"temperature_k":[250.,300.],
                    "wavelength_m":[360e-9,830e-9],"mole_fractions":{"N2":[.92,.92],"O2":[.08,.08]}},
          "provider":{"name":"test","version":"1","absorption_model":"synthetic",
                      "scattering_model":"synthetic","domain_reference":"test fixture",
                      "datasets":[{"path":"table.dat","sha256":file_provenance(table)["sha256"],
                                   "reference":"synthetic"}]},
          "spectral":[{"wavelength_m":w,"gas_absorption_m_inv":[.01,.02],
                       "rayleigh_scattering_m_inv":[.03,.04]} for w in waves]}
    path=tmp_path/"gas.json"
    def save():
        path.write_text(json.dumps(data))
    save()
    rows,ev=gas_optics.load_gas_optics(path,native,waves)
    assert rows==data["spectral"]
    assert ev["provider"]["datasets"][0]["sha256"]==file_provenance(table)["sha256"]
    data["domain"]["pressure_pa"]=[0.,110000.]
    save()
    with pytest.raises(ValueError,match="pressure"):
        gas_optics.load_gas_optics(path,native,waves)
    data["domain"]["pressure_pa"]=[100000.,300000.]
    data["domain"]["mole_fractions"]["O2"]=[.21,.21]
    save()
    with pytest.raises(ValueError,match="O2"):
        gas_optics.load_gas_optics(path,native,waves)
    data["domain"]["mole_fractions"]["O2"]=[.08,.08]
    save()
    with pytest.raises(ValueError,match="wavelength"):
        gas_optics.load_gas_optics(path,native,[500e-9,510e-9])
    table.write_bytes(b"changed")
    with pytest.raises(ValueError,match="fingerprint"):
        gas_optics.load_gas_optics(path,native,waves)
