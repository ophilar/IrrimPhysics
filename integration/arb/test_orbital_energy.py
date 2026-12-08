from fractions import Fraction
from math import nextafter
import pytest
from flint import ctx
from fluxcommon_certified_arithmetic import ball
from irrimphysics.engines.amuse_orbit import specific_orbital_energy,specific_orbital_energy_enclosure

BUDGET=dict(initial_bits=32,target_bits=80,max_bits=256)


@pytest.mark.parametrize("p,v,mu",[
    ((1.,0.,0.),(1.,1.,0.),1.),
    ((1.,0.,0.),(1.,1.,2.**-30),1.),
    ((1.,0.,0.),(1.,nextafter(1.,0.),0.),1.),
    ((3.,4.,5.),(2.,3.,4.),50.),
    ((1e12,2e12,3e12),(1e3,2e3,3e3),1e20),
])
def test_energy_enclosure(p,v,mu):
    before=ctx.prec
    bits,result=specific_orbital_energy_enclosure(p,v,mu,**BUDGET)
    assert ctx.prec==before
    with ctx.workprec(256):
        r=sum(ball(x)**2 for x in p).sqrt()
        direct=sum(ball(x)**2 for x in v)/2-ball(mu)/r
        assert result.overlaps(direct)
    rounded=specific_orbital_energy(p,v,mu)
    if rounded==0.:
        assert result.is_zero()
    else:
        assert result.rel_accuracy_bits()>=80
        assert (result>0)==(rounded>0)
        assert float(result)==pytest.approx(rounded,rel=1e-14,abs=0.)


def test_explicit_budget_and_subulp_excess():
    p=(1.,0.,0.)
    v=(1.,1.,2.**-30)
    _,result=specific_orbital_energy_enclosure(p,v,1.,**BUDGET)
    with ctx.workprec(256):
        assert result.contains(ball(Fraction(1,2**61)))
    with pytest.raises(ArithmeticError,match="precision budget exhausted"):
        specific_orbital_energy_enclosure((3.,4.,5.),(2.,3.,4.),50.,
                                          initial_bits=32,target_bits=32,max_bits=32)
