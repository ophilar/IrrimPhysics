"""Epoch-resolved chemistry with supplied spectral and atmospheric inputs."""
from __future__ import annotations

from pathlib import Path
import json

import numpy as np


def read_spectrum(path: Path):
    """Validate Photochem's native incident spectrum format without rescaling."""
    with path.open(encoding="utf-8") as stream:
        if stream.readline().split() != ["Wavelength(nm)", "SolarFlux(mW/m^2/nm)"]:
            raise ValueError("Expected native Photochem spectrum header and units")
        table = np.loadtxt(stream, ndmin=2)
    if table.shape[1] != 2 or len(table) < 2:
        raise ValueError("Expected a two-column spectral grid")
    wavelength, flux = table.T
    if (not np.isfinite(table).all() or np.any(wavelength <= 0)
            or np.any(np.diff(wavelength) <= 0) or np.any(flux < 0)
            or not np.any(flux > 0)):
        raise ValueError("Invalid incident spectrum")
    return wavelength, flux


def particle_profiles(radii: dict, names: list[str], size: int) -> dict:
    if set(radii) != set(names):
        raise ValueError("Specify a radius in cm for every native particle species")
    result = {}
    for name, radius in radii.items():
        if not np.isfinite(radius) or radius <= 0:
            raise ValueError(f"Invalid particle radius: {name}")
        result[name] = np.full(size, radius, dtype=float)
    return result


def run_epoch(cfg, root: Path, *, epoch_index: int, settings: Path, mechanism: Path,
              spectrum: Path, column: Path, radii: Path, species: list[str],
              spectrum_source: str, column_source: str, output: Path) -> dict:
    from irrimphysics.physics.epochs import select_physical_epochs
    from irrimphysics.physics.stellar import load_mesa_history

    epochs = select_physical_epochs(load_mesa_history(cfg, root), cfg.climate.epoch_flux_targets_earth,
                                    deduplication_years=cfg.climate.epoch_deduplication_years)
    if not 0 <= epoch_index < len(epochs):
        raise ValueError("Epoch index outside current stellar history")
    return run_column(cfg, root, epoch=epochs[epoch_index], settings=settings, mechanism=mechanism,
                      spectrum=spectrum, column=column, radii=radii, species=species,
                      spectrum_source=spectrum_source, column_source=column_source, output=output,
                      epoch_index=epoch_index)


def run_column(cfg, root: Path, *, epoch: dict, settings: Path, mechanism: Path,
               spectrum: Path, column: Path, radii: Path, species: list[str] | None,
               spectrum_source: str, column_source: str, output: Path,
               epoch_index: int | None = None, boundary_vmr: dict | None = None,
               escape_tolerances: dict | None = None) -> dict:
    import photochem
    from photochem import EvoAtmosphere
    from photochem.utils.stars import energy_in_spectrum
    import yaml

    from irrimphysics.config import resolve_repo_path
    from irrimphysics.constants import M_EARTH, R_EARTH, S0
    from irrimphysics.engines.photochem_reference import validate_column, summarize_atmosphere
    from irrimphysics.io import write_json
    from irrimphysics.provenance import file_provenance, python_provenance

    if ((species is not None and (not species or len(set(species)) != len(species)))
            or not spectrum_source.strip() or not column_source.strip()):
        raise ValueError("Specify distinct gas species and both input sources")
    w, f = read_spectrum(spectrum)
    incident = float(energy_in_spectrum(w, f))
    expected = S0 * float(epoch["irradiance_earth"])
    z, p, t, k = validate_column(*np.loadtxt(column).T)
    pressure_tolerance = 1e-6 if escape_tolerances is None else float(escape_tolerances["pressure_relative"])
    if not np.isfinite(pressure_tolerance) or not 0 < pressure_tolerance < 1:
        raise ValueError("Invalid relative chemistry boundary pressure tolerance")
    if abs(p[0]/cfg.atmosphere.surface_pressure_bar - 1) > pressure_tolerance:
        raise ValueError("Climate column surface pressure differs from scenario")
    p = p * 1e6
    native = yaml.safe_load(settings.read_text(encoding="utf-8"))
    native["planet"]["planet-mass"] = cfg.planet.mass_earth * M_EARTH * 1e3
    native["planet"]["planet-radius"] = cfg.planet.radius_earth * R_EARTH * 1e2
    if boundary_vmr is not None:
        from irrimphysics.engines.photochem_profile import reconcile_fixed_pressures

        reconcile_fixed_pressures(native, boundary_vmr, float(p[0]))
    water = native["planet"].get("water", {})
    tropopause = -1.0
    if water.get("gas-rainout", False):
        height_km = float(water["tropopause-altitude"]) / 1e5
        if not z[0] <= height_km <= z[-1]:
            raise ValueError("Tropopause outside supplied climate column")
        tropopause = float(10 ** np.interp(height_km, z, np.log10(p)))
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    derived = output / "settings.yaml"
    derived.write_text(yaml.safe_dump(native, sort_keys=False), encoding="utf-8")
    manifest = {"scenario": cfg.name, "epoch_index": epoch_index, "epoch": epoch,
                "installed_engine_version": photochem.__version__, "runtime": python_provenance(),
                "spectrum_source": spectrum_source, "column_source": column_source,
                "incident_spectrum_w_m2": incident, "mesa_bolometric_w_m2": expected,
                "spectral_to_bolometric_ratio": incident / expected if expected > 0 else None,
                "wavelength_range_nm": [float(w[0]), float(w[-1])],
                "inputs": {name: file_provenance(path) for name, path in {
                    "mesa_track": resolve_repo_path(cfg.star.mesa_track, root), "settings": settings,
                    "derived_settings": derived, "mechanism": mechanism, "spectrum": spectrum,
                    "column": column, "particle_radii": radii}.items()},
                "physical_scenario": cfg.model_dump()}
    write_json(output / "manifest.json", manifest)
    pc = EvoAtmosphere(mechanism_file=str(mechanism.resolve()), settings_file=str(derived),
                       flux_file=str(spectrum.resolve()))
    native_gases = list(pc.dat.species_names[pc.dat.np:pc.dat.nsp])
    if species is None:
        species = native_gases
    if not set(species).issubset(native_gases):
        raise ValueError("Requested output species absent from native gas network")
    particles = particle_profiles(json.loads(radii.read_text(encoding="utf-8")),
                                  pc.dat.species_names[:pc.dat.np], p.size)
    pc.initialize_atmosphere_p(p, t, k, mix=None, particle_radius=particles,
                               persistent=True, tropopause_pressure=tropopause, target_pressure=p[-1])
    if not pc.find_steady_state():
        raise RuntimeError("Photochem epoch failed to reach steady state")
    solved = pc.mole_fraction_dict()
    result = {**manifest, **summarize_atmosphere(solved, float(pc.wrk.tn), species=species),
              "converged": True, "limitations": [
                  "Native chemistry at fixed supplied pressure-temperature-diffusion profile; no climate feedback.",
                  "Spectrum normalization and boundary chemistry are supplied physical assumptions, not inferred from MESA.",
                  "Bolometric comparison is diagnostic; UV accuracy and boundary fluxes require independent evidence."]}
    state = output / "atmosphere.h5"
    pc.model_state().save_to_h5(state)
    result["state"] = file_provenance(state)
    if escape_tolerances is not None:
        from irrimphysics.engines.photochem_profile import export_escape_profile

        if boundary_vmr is None:
            raise ValueError("Escape export requires the qualified climate boundary")
        result["escape_profile"] = export_escape_profile(
            output / "escape_profile.csv", solved=solved, gases=native_gases,
            eddy_cm2_s=pc.var.edd, bottom_cm=float(pc.var.bottom_atmos),
            radius_m=cfg.planet.radius_earth * R_EARTH,
            surface_pressure_bar=float(pc.wrk.surface_pressure),
            expected_pressure_pa=float(p[0])/10, expected_temperature_k=float(t[0]),
            expected_vmr=boundary_vmr, tolerances=escape_tolerances)
    write_json(output / "summary.json", result)
    return result
