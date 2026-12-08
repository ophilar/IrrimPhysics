from pathlib import Path

import pytest

from irrimphysics.config import load_scenario
from irrimphysics.engines.amuse_orbit import check_mass_loss_orbit
from irrimphysics.physics.stellar import StellarState


def test_amuse_orbit_rejects_extrapolation():
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    track = [
        StellarState(1, 1, 1, 1, 5772, 6, 1/36),
        StellarState(100, 1, 1, 1, 5772, 6, 1/36),
    ]
    with pytest.raises(ValueError, match="in-track"):
        check_mass_loss_orbit(
            cfg, track, start_age_yr=0, end_age_yr=20,
            steps=10, initial_true_anomaly_deg=0,
        )


def test_amuse_constant_mass_preserves_orbital_elements():
    pytest.importorskip("amuse.community.hermite.interface")
    cfg = load_scenario(Path("scenarios/aethel/physical.yaml"))
    track = [
        StellarState(1, 1, 1, 1, 5772, 6, 1/36),
        StellarState(100, 1, 1, 1, 5772, 6, 1/36),
    ]
    result = check_mass_loss_orbit(
        cfg, track, start_age_yr=1, end_age_yr=31,
        steps=60, initial_true_anomaly_deg=30,
    )
    assert result["bound"]
    assert result["semimajor_axis_au"] == pytest.approx(6.0, rel=1e-3)
    assert result["eccentricity"] == pytest.approx(cfg.planet.eccentricity, abs=1e-3)


def test_near_parabolic_specific_energy_keeps_sub_ulp_kinetic_excess():
    from math import nextafter
    from fractions import Fraction
    from irrimphysics.engines.amuse_orbit import specific_orbital_energy
    position=(1.,0.,0.)
    assert specific_orbital_energy(position,(1.,1.,0.),1.)==0.
    tiny=2.**-30
    assert specific_orbital_energy(position,(1.,1.,tiny),1.)==tiny**2/2
    below=nextafter(1.,0.)
    expected=float((Fraction(below)**2-1)/2)
    assert specific_orbital_energy(position,(1.,below,0.),1.)==pytest.approx(expected,rel=1e-14,abs=0.)
    with pytest.raises(ValueError,match="zero separation"):
        specific_orbital_energy((0.,0.,0.),(1.,0.,0.),1.)


def test_exact_squared_norm_matches_rational_reference():
    from fractions import Fraction
    from math import ldexp, nextafter, inf
    from random import Random
    from irrimphysics.engines.amuse_orbit import exact_squared_norm
    rng=Random(7)
    cases=[(0.,0.,-0.),(1.,1.,2.**-30),(1e12,2e12,3e12),
           (nextafter(0.,inf),float.fromhex("0x1.fffffffffffffp+1023"),0.)]
    cases.extend(tuple(ldexp(rng.uniform(-1,1),rng.randint(-1000,1000))
                       for _ in range(3)) for _ in range(1000))
    for vector in cases:
        assert exact_squared_norm(vector)==sum(Fraction(x)**2 for x in vector)


def continuous_mass_loss_reference(cfg,g,year_seconds,*,rtol,atol,method):
    """Independent dimensionless integration for a 30-year linear mass loss."""
    from math import cos,sin,sqrt,radians
    import numpy as np
    from scipy.integrate import solve_ivp
    from irrimphysics.constants import AU_M,M_EARTH,M_SUN

    axis=cfg.planet.initial_semimajor_axis_au
    a=axis*AU_M
    planet=cfg.planet.mass_earth*M_EARTH
    mass_ratio=(.9*M_SUN+planet)/(M_SUN+planet)
    tf=30*year_seconds*sqrt(g*(M_SUN+planet)/a**3)
    e=cfg.planet.eccentricity
    theta=radians(30)
    p=1-e*e
    r=p/(1+e*cos(theta))
    state=np.array([r*cos(theta),r*sin(theta),0.,-sin(theta)/sqrt(p),
                    (e+cos(theta))/sqrt(p),0.])

    def rhs(t,y):
        position=y[:3]
        mass=1+(mass_ratio-1)*t/tf
        return np.r_[y[3:],-mass*position/np.linalg.norm(position)**3]

    result=solve_ivp(rhs,(0,tf),state,method=method,rtol=rtol,atol=atol)
    assert result.success
    position,velocity=result.y[:3,-1],result.y[3:,-1]
    energy=np.dot(velocity,velocity)/2-mass_ratio/np.linalg.norm(position)
    eccentricity=np.linalg.norm(np.cross(velocity,np.cross(position,velocity))/mass_ratio
                                -position/np.linalg.norm(position))
    return np.array([-mass_ratio/(2*energy)*axis,eccentricity])


def test_continuous_mass_loss_reference_converges():
    import numpy as np
    from irrimphysics.constants import G,YEAR_S
    cfg=load_scenario(Path("scenarios/aethel/physical.yaml"))
    coarse=continuous_mass_loss_reference(cfg,G,YEAR_S,method="DOP853",rtol=1e-11,atol=1e-13)
    fine=continuous_mass_loss_reference(cfg,G,YEAR_S,method="DOP853",rtol=1e-13,atol=1e-15)
    independent=continuous_mass_loss_reference(cfg,G,YEAR_S,method="RK45",rtol=1e-12,atol=1e-14)
    np.testing.assert_allclose(coarse,fine,rtol=0,atol=1e-9)
    np.testing.assert_allclose(independent,fine,rtol=0,atol=1e-9)


def test_native_mass_loss_step_refinement():
    pytest.importorskip("amuse.community.hermite.interface")
    import numpy as np
    from amuse.units import constants,units
    cfg=load_scenario(Path("scenarios/aethel/physical.yaml"))
    g=constants.G.value_in(units.m**3/(units.kg*units.s**2))
    year_seconds=(1|units.yr).value_in(units.s)
    reference=continuous_mass_loss_reference(cfg,g,year_seconds,method="DOP853",rtol=1e-13,atol=1e-15)
    track=[StellarState(1,1,1,1,5772,6,1/36),
           StellarState(31,.9,1,1,5772,6/.9,1/36)]
    errors=[]
    for steps in (8,16,32,64):
        result=check_mass_loss_orbit(cfg,track,start_age_yr=1,end_age_yr=31,
                                    steps=steps,initial_true_anomaly_deg=30)
        assert result["bound"]
        actual=np.array([result["semimajor_axis_au"],result["eccentricity"]])
        errors.append(float(np.max(np.abs(actual-reference)/[cfg.planet.initial_semimajor_axis_au,1.])))
    # Refinement must reduce the discrepancy; the native integrator may
    # eventually impose its own accuracy floor, so do not assert an exact order.
    assert errors[-1]<errors[0]
    assert errors[-1]<1e-3
