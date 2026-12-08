"""Independent Newtonian orbital check with a prescribed MESA mass history."""

from __future__ import annotations

from math import cos, hypot, isfinite, radians, sin, sqrt
from fractions import Fraction
from typing import Sequence

import numpy as np

from irrimphysics.config import ScenarioConfig
from irrimphysics.constants import AU_M, M_EARTH, M_SUN
from irrimphysics.physics.stellar import StellarState


def exact_squared_norm(vector):
    """Exact squared norm of finite binary64 components.

    Their integer-ratio denominators are powers of two, so the largest
    is a common denominator. Reduce the sum once rather than constructing
    and normalizing a Fraction for every squared component.
    """
    ratios=[x.as_integer_ratio() for x in vector]
    denominator=max(d for n,d in ratios)
    return Fraction(sum((n*(denominator//d))**2 for n,d in ratios),denominator**2)


def orbital_energy_invariants(position,velocity,mu):
    """Exact squared norms and gravitational parameter of the represented state."""
    p,v=tuple(map(float,position)),tuple(map(float,velocity))
    mu=float(mu)
    if len(p)!=3 or len(v)!=3 or not all(isfinite(x) for x in (*p,*v,mu)) or mu<=0:
        raise ValueError("Require finite three-dimensional state and positive gravitational parameter")
    r2=exact_squared_norm(p)
    if r2==0:
        raise ValueError("Orbital energy undefined at zero separation")
    v2=exact_squared_norm(v)
    mu_exact=Fraction(mu)
    numerator=v2**2-4*mu_exact**2/r2
    return p,r2,v2,mu_exact,numerator


def energy_denominator(v2,mu,r):
    """Denominator of E=(v²-2μ/r)/2 after rationalization."""
    return 2*(v2+2*(mu/r))


def specific_orbital_energy(position,velocity,mu):
    """Stable specific two-body energy for the represented relative state.

    The rationalized numerator has the exact sign of the energy. This
    certifies the instantaneous algebraic bound/unbound test, not the
    numerical trajectory or the physical mass-loss approximation.
    """
    p,_,v2,mu_exact,numerator=orbital_energy_invariants(position,velocity,mu)
    if numerator==0:
        return 0.
    denominator=energy_denominator(float(v2),float(mu_exact),hypot(*p))
    if not isfinite(denominator) or denominator<=0:
        raise ArithmeticError("Orbital energy scale outside binary64 range")
    result=float(numerator/Fraction(denominator))
    if not isfinite(result) or result==0:
        raise ArithmeticError("Nonzero orbital energy outside binary64 range")
    return result


def specific_orbital_energy_enclosure(position,velocity,mu,*,target_bits,max_bits,initial_bits):
    """Certified scalar energy in an explicitly selected serial Arb environment.

    The native integrator and its trajectory-error assessment are unchanged.
    """
    from flint import arb
    from fluxcommon_certified_arithmetic import ball,adaptive_enclosure
    _,r2,v2,mu_exact,numerator=orbital_energy_invariants(position,velocity,mu)
    def evaluate():
        if numerator==0:
            return (arb(0),)
        return (ball(numerator)/energy_denominator(ball(v2),ball(mu_exact),ball(r2).sqrt()),)
    return adaptive_enclosure(evaluate,target_bits=target_bits,max_bits=max_bits,initial_bits=initial_bits)


def check_mass_loss_orbit(
    cfg: ScenarioConfig,
    stellar: Sequence[StellarState],
    *,
    start_age_yr: float,
    end_age_yr: float,
    steps: int,
    initial_true_anomaly_deg: float,
) -> dict:
    """Check a finite interval, initialized on the adiabatic orbit.

    Stellar mass is linearly interpolated and held at each integration
    interval's midpoint. Repeat with finer steps to assess convergence.
    This is an isolated, isotropic mass-loss, point-mass diagnostic.
    """
    ages = np.array([s.age_yr for s in stellar], dtype=float)
    masses = np.array([s.mass_solar for s in stellar], dtype=float)
    if (
        len(ages) < 2 or not np.isfinite(ages).all()
        or not np.isfinite(masses).all() or np.any(masses <= 0)
        or np.any(np.diff(ages) <= 0)
    ):
        raise ValueError("AMUSE requires a finite, strictly increasing stellar track")
    if not (
        isfinite(start_age_yr) and isfinite(end_age_yr)
        and ages[0] <= start_age_yr < end_age_yr <= ages[-1]
        and steps > 0 and isfinite(initial_true_anomaly_deg)
    ):
        raise ValueError("Specify a valid in-track interval, positive steps and finite phase")

    from amuse.community.hermite.interface import Hermite
    from amuse.datamodel import Particles
    from amuse.units import constants, nbody_system, units

    g = constants.G.value_in(units.m**3 / (units.kg * units.s**2))
    initial_mass = float(np.interp(start_age_yr, ages, masses))
    final_mass = float(np.interp(end_age_yr, ages, masses))
    a0 = cfg.planet.initial_semimajor_axis_au * masses[0] / initial_mass * AU_M
    e0 = cfg.planet.eccentricity
    m1 = initial_mass * M_SUN
    m2 = cfg.planet.mass_earth * M_EARTH
    mu = g * (m1 + m2)
    theta = radians(initial_true_anomaly_deg)
    p = a0 * (1 - e0**2)
    r = p / (1 + e0 * cos(theta))
    relative_position = np.array([r * cos(theta), r * sin(theta), 0.0])
    relative_velocity = sqrt(mu / p) * np.array([-sin(theta), e0 + cos(theta), 0.0])
    particles = Particles(2)
    particles.mass = units.kg.new_quantity([m1, m2])
    particles.position = units.m.new_quantity(
        np.stack([-m2 * relative_position, m1 * relative_position]) / (m1 + m2)
    )
    particles.velocity = (units.m / units.s).new_quantity(
        np.stack([-m2 * relative_velocity, m1 * relative_velocity]) / (m1 + m2)
    )
    particles.radius = units.m.new_quantity([0.0, 0.0])
    converter = nbody_system.nbody_to_si(
        (m1 + m2) | units.kg, a0 | units.m
    )
    # Include every stellar-track knot in the requested interval.
    grid = np.unique(np.concatenate([
        np.linspace(start_age_yr, end_age_yr, steps + 1),
        ages[(ages > start_age_yr) & (ages < end_age_yr)],
    ]))
    solver = Hermite(converter)
    try:
        solver.particles.add_particles(particles)
        for left, right in zip(grid[:-1], grid[1:]):
            mass = float(np.interp(left + (right - left) / 2, ages, masses))
            solver.particles[0].mass = (mass * M_SUN) | units.kg
            solver.evolve_model(float(right - start_age_yr) | units.yr)
        particles = solver.particles.copy()
    finally:
        solver.stop()

    positions = particles.position.value_in(units.m)
    velocities = particles.velocity.value_in(units.m / units.s)
    position = positions[1] - positions[0]
    velocity = velocities[1] - velocities[0]
    distance = hypot(*position)
    final_mu = g * (final_mass * M_SUN + m2)
    energy = specific_orbital_energy(position,velocity,final_mu)
    angular_momentum = np.cross(position, velocity)
    eccentricity = float(np.linalg.norm(
        np.cross(velocity, angular_momentum) / final_mu - position / distance
    ))
    semimajor_axis = -final_mu / (2 * energy) / AU_M if energy != 0 else None
    expected_axis = a0 / AU_M * initial_mass / final_mass
    return {
        "engine": "AMUSE Hermite",
        "start_age_yr": start_age_yr,
        "end_age_yr": end_age_yr,
        "initial_true_anomaly_deg": initial_true_anomaly_deg,
        "integration_intervals": len(grid) - 1,
        "initial_stellar_mass_solar": initial_mass,
        "final_stellar_mass_solar": final_mass,
        "bound": energy < 0,
        "semimajor_axis_au": semimajor_axis,
        "adiabatic_semimajor_axis_au": expected_axis,
        "fractional_axis_difference": (
            semimajor_axis / expected_axis - 1 if semimajor_axis is not None else None
        ),
        "eccentricity": eccentricity,
        "initial_eccentricity": e0,
        "limitations": [
            "Initial orbit is assumed adiabatic; this is a local diagnostic, not a full history.",
            "Only point-mass gravity and prescribed isotropic stellar mass change are included.",
            "Convergence must be assessed with finer mass-update steps.",
            "The energy sign is exact for the represented relative state and gravitational parameter, not a trajectory error bound.",
        ],
    }
