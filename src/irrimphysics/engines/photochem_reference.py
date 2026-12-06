"""Modern Earth reference using Photochem's native tutorial inputs."""
from __future__ import annotations

from pathlib import Path
from math import isfinite

import numpy as np

SPECIES = ("H2O", "N2", "O2", "CO2", "O3", "CH4", "CO", "N2O")


def validate_column(altitude, pressure, temperature, eddy):
    arrays = tuple(np.asarray(x, dtype=float) for x in (altitude, pressure, temperature, eddy))
    z, p, t, k = arrays
    if (z.ndim != 1 or z.size < 2 or any(a.shape != z.shape for a in arrays)
            or any(not np.isfinite(a).all() for a in arrays)
            or np.any(np.diff(z) <= 0) or np.any(np.diff(p) >= 0)
            or np.any(p <= 0) or np.any(t <= 0) or np.any(k <= 0)):
        raise ValueError("Invalid atmospheric pressure-temperature-diffusion column")
    return arrays


def summarize_atmosphere(atmosphere: dict, time_s: float, *, species=SPECIES) -> dict:
    p = np.asarray(atmosphere["pressure"], dtype=float)
    t = np.asarray(atmosphere["temp"], dtype=float)
    z = np.asarray(atmosphere["alt"], dtype=float)
    validate_column(z, p, t, np.ones_like(p))
    if not isfinite(time_s) or time_s <= 0:
        raise ValueError("Atmospheric model did not advance time")
    gases = {}
    for name in species:
        x = np.asarray(atmosphere[name], dtype=float)
        if x.shape != p.shape or not np.isfinite(x).all() or np.any((x < 0) | (x > 1)):
            raise ValueError(f"Invalid gas mixing ratio: {name}")
        gases[name] = {"lowest_level_vmr": float(x[0]), "peak_vmr": float(x.max()),
                       "peak_pressure_bar": float(p[x.argmax()] / 1e6)}
    return {"integration_time_s": time_s, "levels": int(p.size), "gases": gases,
            "pressure_bar": (p / 1e6).tolist(), "temperature_k": t.tolist(),
            "altitude_km": (z / 1e5).tolist(),
            "mixing_ratios": {name: np.asarray(atmosphere[name]).tolist() for name in species}}


def run_earth_reference(checkout: Path, output: Path) -> dict:
    import photochem
    from photochem import EvoAtmosphere
    from photochem.utils import stars, zahnle_rx_and_thermo_files
    from irrimphysics.io import write_json
    from irrimphysics.provenance import file_provenance, python_provenance
    import subprocess
    import yaml

    checkout = checkout.resolve(strict=True)
    inputs = checkout / "docs" / "tutorials" / "rocky_planet_photochemistry"
    settings = inputs / "settings.yaml"
    column = inputs / "modern_earth_profile.txt"
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=checkout, text=True).strip():
        raise ValueError("Photochem reference checkout must be clean")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
    z, p, t, k = validate_column(*np.loadtxt(column).T)
    p = p * 1e6  # bar -> dyn/cm^2
    tropopause_km = yaml.safe_load(settings.read_text())["planet"]["water"]["tropopause-altitude"] / 1e5
    if not z[0] <= tropopause_km <= z[-1]:
        raise ValueError("Tropopause outside native column")
    tropopause_pressure = 10 ** np.interp(tropopause_km, z, np.log10(p))
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    mechanism = output / "mechanism.yaml"
    spectrum = output / "spectrum.txt"
    zahnle_rx_and_thermo_files(atoms_names=["H", "He", "N", "O", "C", "S"],
                              rxns_filename=str(mechanism), thermo_filename=None,
                              remove_reaction_particles=True)
    stars.solar_spectrum(outputfile=str(spectrum))
    manifest = {"case": "Modern Earth tutorial", "tutorial_commit": commit,
                "installed_engine_version": photochem.__version__, "runtime": python_provenance(),
                "inputs": {name: file_provenance(path) for name, path in
                           {"settings": settings, "column": column, "mechanism": mechanism,
                            "stellar_spectrum": spectrum}.items()}}
    write_json(output / "reference_manifest.json", manifest)
    pc = EvoAtmosphere(mechanism_file=str(mechanism), settings_file=str(settings), flux_file=str(spectrum))
    pc.initialize_atmosphere_p(p, t, k, mix=None,
                               particle_radius={"H2Oaer": np.full(p.size, 1e-3)},
                               persistent=True, tropopause_pressure=tropopause_pressure,
                               target_pressure=p[-1])
    converged = pc.find_steady_state()
    if not converged:
        raise RuntimeError("Photochem Modern Earth reference did not converge")
    result = {**manifest, **summarize_atmosphere(pc.mole_fraction_dict(), float(pc.wrk.tn)),
              "converged": True,
              "limitations": ["Native steady state and profile bounds are not independent scientific validation.",
                              "Modern Earth surface fluxes and spectrum are reference inputs, not Aethel inputs.",
                              "Installed reaction data and solver build require independent provenance for promotion."]}
    state = output / "atmosphere.h5"
    pc.model_state().save_to_h5(state)
    result["state"] = file_provenance(state)
    write_json(output / "reference_summary.json", result)
    return result
