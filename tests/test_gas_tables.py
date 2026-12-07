import numpy as np
import pytest
from irrimphysics.engines.gas_tables import evaluate_table


def test_monochromatic_mixture_table(tmp_path):
    nc=pytest.importorskip("netCDF4")
    table=tmp_path/"gas.nc"
    with nc.Dataset(table,"w") as ds:
        for name,axis,unit in (("w",[505.,500.],"nm"),("p",[1.,3.],"bar"),
                                ("t",[250.,300.],"K"),("x_O2",[.08],"1")):
            ds.createDimension(name,len(axis))
            v=ds.createVariable(name,"f8",(name,))
            v.units=unit
            v[:]=axis
        v=ds.createVariable("sigma_a","f8",("t","w","p","x_O2"))
        v.units="km^-1"
        v[:]=np.array([[[[t/50+w/5+p] for p in (1.,3.)]
                         for w in (505.,500.)] for t in (250.,300.)])
    state={"p":[200000.,300000.],"tmp":[275.,300.]}
    names=["N2","O2"]
    vmr=np.array([[.92,.92],[.08,.08]])
    waves=[500e-9,502.5e-9,505e-9]
    kw={"max_table_bytes":4096,"max_gap_nm":6.}
    result,domain=evaluate_table(table,"sigma_a",{"N2":.92},state,names,vmr,waves,**kw)
    expected=np.array([[t/50+w/5+p for t,p in ((275.,2.),(300.,3.))]
                       for w in (500.,502.5,505.)])*1e-3
    np.testing.assert_allclose(result,expected,rtol=1e-12)
    assert domain["pressure_pa"]==[1e5,3e5]
    with pytest.raises(ValueError,match="gap"):
        evaluate_table(table,"sigma_a",{"N2":.92},state,names,vmr,waves,
                       max_table_bytes=4096,max_gap_nm=4.)
    with pytest.raises(ValueError,match="N2"):
        evaluate_table(table,"sigma_a",{"N2":.79},state,names,vmr,waves,**kw)
    with pytest.raises(ValueError,match="domain"):
        evaluate_table(table,"sigma_a",{"N2":.92},dict(state,p=[400000.,3e5]),names,vmr,waves,**kw)
