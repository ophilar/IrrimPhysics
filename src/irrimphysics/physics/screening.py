"""Low-fidelity analytic screening model.

This backend exists to validate plumbing and reject obviously impossible parameter
sets cheaply. It is not a replacement for VPLanet, MESA, REBOUND, climate, or
interior-structure engines.
"""

from __future__ import annotations

from math import pi, sqrt

from irrimphysics.model import PhysicalHistory, PhysicalParameters, PhysicalState

G = 6.67430e-11
M_EARTH = 5.9722e24
R_EARTH = 6.371e6
G_EARTH = 9.80665
RHO_WATER = 1000.0


class ScreeningSimulator:
    model_name = "analytic-screening"
    model_version = "0.1.0"

    def simulate(self, p: PhysicalParameters) -> PhysicalHistory:
        if p.planet_mass_earth <= 0 or p.planet_radius_earth <= 0:
            raise ValueError("Planet mass and radius must be positive.")
        if p.initial_semimajor_axis_au <= 0:
            raise ValueError("Semimajor axis must be positive.")
        if not 0 <= p.water_mass_fraction < 1:
            raise ValueError("Water mass fraction must be in [0, 1).")

        mass = p.planet_mass_earth * M_EARTH
        radius = p.planet_radius_earth * R_EARTH
        gravity = G * mass / radius**2
        density = mass / ((4.0 / 3.0) * pi * radius**3)
        escape_velocity = sqrt(2.0 * G * mass / radius)

        area = 4.0 * pi * radius**2
        water_mass = p.water_mass_fraction * mass
        water_depth = water_mass / (area * RHO_WATER)
        basal_pressure = RHO_WATER * gravity * water_depth

        state = PhysicalState(
            time_gyr=0.0,
            values={
                "surface_gravity_m_s2": gravity,
                "surface_gravity_earth": gravity / G_EARTH,
                "mean_density_kg_m3": density,
                "escape_velocity_m_s": escape_velocity,
                "global_equivalent_water_depth_m": water_depth,
                "water_basal_pressure_pa": basal_pressure,
            },
        )
        return PhysicalHistory(
            parameters=p,
            states=[state],
            model_name=self.model_name,
            model_version=self.model_version,
            metadata={"fidelity": "screening-only"},
        )
