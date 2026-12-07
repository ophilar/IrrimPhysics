import numpy as np
import pytest

from irrimphysics.engines.agni_column import build_column


def column(reverse=False):
    p = np.array([80., 20.])
    r = np.array([110., 130.])
    t = np.array([280., 250.])
    pl = np.array([100., 40., 10.])
    rl = np.array([100., 120., 140.])
    k = np.array([0., 2., 4.])
    x = np.array([[0.9, 0.8], [0.1, 0.2]])
    if reverse:
        p,r,t,pl,rl,k,x = p[::-1],r[::-1],t[::-1],pl[::-1],rl[::-1],k[::-1],x[:,::-1]
    return build_column(p,r,t,pl,rl,k,290.,["N2","CO2"],x,
                        kzz_floor_m2_s=1., diffusion_source="explicit test floor")


@pytest.mark.parametrize("reverse", [False, True])
def test_native_column_orientation_and_surface_anchor(reverse):
    structure, gases, diagnostics = column(reverse)
    assert structure["pressure_pa"].tolist() == [100,80,20]
    assert structure["radius_m"].tolist() == [100,110,130]
    assert structure["temperature_k"].tolist() == [290,280,250]
    assert gases["N2"].tolist() == [0.9,0.9,0.8]
    assert np.all(structure["kzz_m2_s"] >= 1)
    assert diagnostics["native_zero_diffusion_levels"] == 1
    assert diagnostics["floor_applied_levels"] == 2


def test_reject_invalid_native_geometry():
    with pytest.raises(ValueError, match="cell centres"):
        build_column([110,20],[110,130],[280,250],[100,40,10],[100,120,140],
                     [0,2,4],290,["N2"],[[1,1]],kzz_floor_m2_s=1,
                     diffusion_source="explicit test")


def test_native_optical_state_preserves_layers_and_molecules(tmp_path):
    netCDF4=pytest.importorskip("netCDF4")
    from irrimphysics.engines.agni_column import export_optical_state
    from irrimphysics.provenance import file_provenance
    native=tmp_path/"atm.nc"
    with netCDF4.Dataset(native,"w") as ds:
        for name,n in (("nlev_c",2),("nlev_l",3),("ngases",2),("nchars",4)):
            ds.createDimension(name,n)
        for name in ("solved","converged"):
            ds.createVariable(name,"S1",()).assignValue(b"y")
        for name,values in (("p",[20.,80.]),("r",[130.,110.]),("tmp",[250.,280.])):
            ds.createVariable(name,"f8",("nlev_c",))[:]=values
        for name,values in (("pl",[10.,40.,100.]),("rl",[140.,120.,100.])):
            ds.createVariable(name,"f8",("nlev_l",))[:]=values
        ds.createVariable("gases","S1",("nchars","ngases"))[:]=np.array(
            [list("N2  "),list("CO2 ")],dtype="S1").T
        ds.createVariable("x_gas","f8",("nlev_c","ngases"))[:]=[[.8,.2],[.9,.1]]
    report=export_optical_state(native,tmp_path/"optical.json")
    assert report["pressure_pa"]==[20.,80.]
    assert report["radius_edges_m"]==[140.,120.,100.]
    assert report["mole_fractions"]=={"N2":[.8,.9],"CO2":[.2,.1]}
    assert report["native"]==file_provenance(native)
