"""Conditional XUV escape integration using native ZEPHYRUS rates."""
from __future__ import annotations

import csv
from importlib.metadata import version
from math import isfinite, pi
from pathlib import Path

import numpy as np

from irrimphysics.constants import AU_M, M_EARTH, M_SUN, R_EARTH, S0, YEAR_S
from irrimphysics.physics.escape import atmosphere_mass_screen
from irrimphysics.physics.stellar import validated_stellar_states


def load_xuv_history(path: Path) -> tuple[np.ndarray, np.ndarray]:
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not {"age_yr", "luminosity_xuv_w"}.issubset(reader.fieldnames):
            raise ValueError("XUV history requires age_yr and luminosity_xuv_w")
        rows = np.array([(float(row["age_yr"]), float(row["luminosity_xuv_w"])) for row in reader])
    if (rows.ndim != 2 or len(rows) < 2 or not np.isfinite(rows).all()
            or np.any(rows < 0) or np.any(np.diff(rows[:, 0]) <= 0)):
        raise ValueError("Require at least two strictly ordered, finite nonnegative XUV samples")
    return rows[:, 0], rows[:, 1]


def forcing_grid(stellar, xuv_age, xuv_luminosity):
    xuv_age, xuv_luminosity = map(lambda x: np.asarray(x, dtype=float), (xuv_age, xuv_luminosity))
    if (xuv_age.ndim != 1 or xuv_age.size < 2 or xuv_luminosity.shape != xuv_age.shape
            or not np.isfinite(xuv_age).all() or not np.isfinite(xuv_luminosity).all()
            or np.any(xuv_age < 0) or np.any(xuv_luminosity < 0)
            or np.any(np.diff(xuv_age) <= 0)):
        raise ValueError("Invalid XUV forcing arrays")
    states, orbit_constant = validated_stellar_states(stellar)
    ages = np.array([s.age_yr for s in states])
    if len(ages) < 2 or xuv_age[0] < ages[0] or xuv_age[-1] > ages[-1]:
        raise ValueError("XUV interval must be entirely inside the MESA history")
    grid = np.union1d(xuv_age, ages[(ages >= xuv_age[0]) & (ages <= xuv_age[-1])])
    mass_solar = np.interp(grid, ages, [s.mass_solar for s in states])
    orbit_au = orbit_constant / mass_solar
    mass = mass_solar * M_SUN
    orbit = orbit_au * AU_M
    bolometric = S0 * np.interp(grid, ages, [s.luminosity_solar for s in states]) / orbit_au**2
    flux = np.interp(grid, xuv_age, xuv_luminosity) / (4 * pi * orbit**2)
    if np.any(flux > bolometric):
        raise ValueError("XUV flux exceeds MESA bolometric flux")
    return grid, mass, orbit, flux


def xuv_escape_screen(cfg, stellar, *, history: Path, source: str,
                      efficiencies: list[float], absorption_radius_ratio: float) -> dict:
    from zephyrus.escape import EL_escape
    from irrimphysics.provenance import file_provenance

    if (not source.strip() or not efficiencies
            or any(not isfinite(e) or not 0 <= e <= 1 for e in efficiencies)
            or not isfinite(absorption_radius_ratio) or absorption_radius_ratio < 1):
        raise ValueError("Require explicit XUV source, physical efficiencies and absorption radius ratio >= 1")
    ages, luminosity = load_xuv_history(history)
    grid, mass, orbit, flux = forcing_grid(stellar, ages, luminosity)
    rp = cfg.planet.radius_earth * R_EARTH
    mp = cfg.planet.mass_earth * M_EARTH
    rxuv = rp * absorption_radius_ratio
    inventory = atmosphere_mass_screen(cfg)
    cases = []
    for efficiency in sorted(set(efficiencies)):
        rates = np.array([EL_escape(True, float(a), cfg.planet.eccentricity, mp,
                                    float(ms), efficiency, rp, rxuv, float(f), scaling=2)
                          for a, ms, f in zip(orbit, mass, flux, strict=True)])
        if not np.isfinite(rates).all() or np.any(rates < 0):
            raise ValueError("Invalid native ZEPHYRUS rate")
        potential = np.concatenate(([0.0], np.cumsum(
            (rates[:-1] + rates[1:]) * 0.5 * np.diff(grid) * YEAR_S)))
        if not np.isfinite(potential).all():
            raise ValueError("Nonfinite integrated loss")
        cases.append({"efficiency": efficiency, "potential_escape_kg": float(potential[-1]),
                      "potential_escape_to_initial_atmosphere_ratio": float(potential[-1] / inventory),
                      "potential_escape_history_kg": potential.tolist(), "rate_kg_s": rates.tolist()})
    return {"model": "ZEPHYRUS native energy-limited escape, scaling=2",
            "engine_version": version("fwl-zephyrus"), "xuv_source": source,
            "xuv_input": file_provenance(history), "absorption_radius_ratio": absorption_radius_ratio,
            "initial_atmosphere_inventory_kg": inventory, "age_yr": grid.tolist(),
            "incident_xuv_w_m2": flux.tolist(), "cases": cases,
            "limitations": ["Supplied luminosity history, interpolated only within its own interval.",
                            "Fixed mass and radius, explicit constant absorption radius and efficiency; orbital distance at semimajor axis.",
                            "Native energy-limited rates with tidal correction; trapezoidal integration on merged input grids.",
                            "Potential escaped mass is an energy-limited sensitivity, not predicted loss of bulk nitrogen or oxygen.",
                            "No supply, diffusion, thermospheric cooling, replenishment or magnetic/nonthermal escape model.",
                            "Compare the potential with the inventory only as a diagnostic; do not subtract it from the wind screen."]}
