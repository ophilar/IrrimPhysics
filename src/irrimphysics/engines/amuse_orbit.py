"""Independent Newtonian orbital check with a prescribed MESA mass history."""

from __future__ import annotations

from math import cos, isfinite, radians, sin, sqrt
from typing import Sequence

import numpy as np

from irrimphysics.config import ScenarioConfig
from irrimphysics.constants import AU_M, M_EARTH, M_SUN
from irrimphysics.physics.stellar import StellarState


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
    distance = float(np.linalg.norm(position))
    final_mu = g * (final_mass * M_SUN + m2)
    energy = float(np.dot(velocity, velocity)) / 2 - final_mu / distance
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
        ],
    }
