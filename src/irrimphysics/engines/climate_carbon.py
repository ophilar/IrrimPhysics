"""Conditional surface carbonate–AGNI equilibrium at one stellar epoch."""
from __future__ import annotations

from math import isfinite, isclose
import os
import json
from pathlib import Path
import subprocess

import numpy as np

from irrimphysics.agni import write_agni_state
from irrimphysics.engines.carbonate import partition_carbon
from irrimphysics.io import write_json
from irrimphysics.provenance import engine_provenance, file_provenance, verify_vendor_checkout

BACKGROUND_MOLAR_MASSES = {"N2": 0.028014, "O2": 0.031998, "H2O": 0.018015}


def candidate_vmr(state: dict, co2: float) -> dict[str, float]:
    background = {k: float(v) for k, v in state["background_vmr"].items()}
    if (not background or not set(background).issubset(BACKGROUND_MOLAR_MASSES)
            or any(not isfinite(v) or v < 0 for v in background.values())
            or not isclose(sum(background.values()), 1, abs_tol=1e-8, rel_tol=0)
            or not isfinite(co2) or not 0 < co2 < 1):
        raise ValueError("Require explicit normalized N2/O2/H2O background and physical CO2 VMR")
    mmw = sum(BACKGROUND_MOLAR_MASSES[k] * v for k, v in background.items())
    if not isclose(mmw, float(state["background_molar_mass_kg_mol"]), rel_tol=1e-6):
        raise ValueError("Background molar mass inconsistent with composition")
    return {**{k: v * (1-co2) for k, v in background.items()}, "CO2": co2}


def read_agni_boundary(path: Path) -> dict:
    from netCDF4 import Dataset

    with Dataset(path) as ds:
        ds.set_auto_chartostring(False)
        def scalar(name):
            return np.asarray(ds[name][...]).item()
        def yes(name):
            value = scalar(name)
            return value in (b"y", "y")
        if not yes("solved") or not yes("converged"):
            raise ValueError("Native AGNI solver did not converge")
        temperature = float(scalar("tmp_surf"))
        p = np.asarray(ds["p"][:], dtype=float)
        edge = np.asarray(ds["pl"][:], dtype=float)
        if (not isfinite(temperature) or temperature <= 0 or not np.isfinite(p).all()
                or not np.isfinite(edge).all() or np.any(p <= 0) or np.any(edge <= 0)):
            raise ValueError("Invalid native AGNI boundary state")
        gas_var = ds["gases"]
        chars = np.moveaxis(np.ma.filled(gas_var[:], b" "), gas_var.dimensions.index("ngases"), 0)
        names = [b"".join(row.tolist()).decode("ascii").strip(" \x00") for row in chars]
        x = ds["x_gas"]
        by_gas = np.transpose(np.asarray(x[:], dtype=float),
                              (x.dimensions.index("ngases"), x.dimensions.index("nlev_c")))
        vmr = dict(zip(names, by_gas[:, int(np.argmax(p))].tolist(), strict=True))
        if (not vmr or len(vmr) != len(names)
                or any(not isfinite(v) or v < 0 for v in vmr.values())
                or not isclose(sum(vmr.values()), 1, rel_tol=0, abs_tol=1e-5)):
            raise ValueError("Invalid native AGNI near-surface composition")
        pressure = float(np.max(edge))
        return {"temperature_k": temperature, "pressure_pa": pressure,
                "lowest_cell_vmr": vmr, "co2_partial_pressure_proxy_pa": pressure * vmr.get("CO2", 0.0)}


def residuals(candidate, native, updated, vmr):
    target = candidate["atmosphere"]
    pco2 = target["co2_partial_pressure_pa"]
    return {
        "temperature_k": abs(native["temperature_k"] - candidate["state"]["temperature_k"]),
        "co2_partition_relative": abs(updated["atmosphere"]["co2_partial_pressure_pa"] - pco2) / pco2,
        "co2_native_relative": abs(native["co2_partial_pressure_proxy_pa"] - pco2) / pco2,
        "surface_pressure_relative": abs(native["pressure_pa"] - target["pressure_pa"]) / target["pressure_pa"],
        "max_vmr_absolute": max(abs(native["lowest_cell_vmr"].get(k, 0)-vmr.get(k, 0))
                                for k in set(vmr) | set(native["lowest_cell_vmr"])),
    }


def require_agni_locks(root: Path) -> dict:
    """Reject direct execution without a reviewed and installed AGNI environment."""
    manifest = root / "locks/agni-Manifest.toml"
    data = root / "locks/agni-data.json"
    installed = root / "vendor/agni/Manifest.toml"
    if not manifest.is_file() or not data.is_file():
        raise RuntimeError("AGNI requires reviewed Julia and scientific-data locks")
    if not installed.is_file() or file_provenance(installed)["sha256"] != file_provenance(manifest)["sha256"]:
        raise RuntimeError("AGNI Julia environment differs from the reviewed manifest")
    for engine in ("agni", "socrates", "fastchem"):
        verify_vendor_checkout(root / "vendor" / engine, engine)
    spectrum = "spectral_files/Dayspring/16"
    entries = json.loads(data.read_text(encoding="utf-8"))
    for name in ("Dayspring.sf", "Dayspring.sf_k"):
        matching = [row for row in entries if row["directory"] == spectrum and row["name"] == name]
        actual = root / "vendor/agni/res" / spectrum / name
        if len(matching) != 1 or not actual.is_file() or file_provenance(actual)["sha256"] != matching[0]["sha256"]:
            raise RuntimeError("AGNI spectrum differs from the reviewed data lock")
    return {"julia_manifest": file_provenance(manifest), "data_lock": file_provenance(data)}


def agni_environment(root: Path) -> dict:
    return {**os.environ, "RAD_DIR": str(root / "vendor/socrates"),
            "RAD_BIN": str(root / "vendor/socrates/bin") + "/",
            "FC_DIR": str(root / "vendor/fastchem"), "LD_LIBRARY_PATH": "",
            "JULIA_LOAD_PATH": "@:@stdlib",
            "JULIA_DEPOT_PATH": str(root / ".venv/julia-depot"),
            "JULIA_PKG_OFFLINE": "true"}


def agni_context(root: Path, julia: Path):
    """Resolve the shared native climate engine and spectral input provenance."""
    import netCDF4

    root = root.resolve()
    julia = julia.resolve(strict=True)
    locked_inputs = require_agni_locks(root)
    subprocess.run([str(julia), "--startup-file=no", "-e",
                    'VERSION == v"1.13.4" || error("Expected Julia 1.13.4")'],
                   env=agni_environment(root), cwd=root, check=True, timeout=30)
    engine = engine_provenance(root)
    if not engine["agni_commit"] or not engine["socrates_commit"]:
        raise ValueError("Require initialized native AGNI and SOCRATES checkouts")
    script = root / "vendor/agni/agni.jl"
    spectral = root / "vendor/agni/res/spectral_files/Dayspring/16/Dayspring.sf"
    inputs = {**locked_inputs, "julia": file_provenance(julia), "agni_script": file_provenance(script),
              "spectral_file": file_provenance(spectral),
              "spectral_coefficients": file_provenance(Path(str(spectral) + "_k"))}
    return root, julia, script, engine, inputs


def run_agni_boundary(cfg, epoch, *, root, julia, script, directory, heat, vmr,
                      pressure_pa, temperature, aerosol_bundle=None, aerosol_mmr=None):
    if (aerosol_bundle is None) != (aerosol_mmr is None):
        raise ValueError("Require both aerosol bundle and mixing ratio")
    env = agni_environment(root)
    aerosol_inputs = {}
    if aerosol_bundle is not None:
        from irrimphysics.engines.aerosol import stage_agni_aerosol
        aerosol_inputs = stage_agni_aerosol(aerosol_bundle, root / "vendor/agni/res/spectral_files/Dayspring/16/Dayspring.sf", directory / "aerosol")
        env["AGNI_DIR_scattering"] = str((directory / "aerosol").resolve())
    config = write_agni_state(cfg, epoch, directory / "agni.toml",
                              output_directory=directory / "native", q_int=heat,
                              vmr=vmr, surface_pressure_bar=pressure_pa/1e5,
                              initial_temperature_k=temperature, aerosol_mmr=aerosol_mmr)
    with (directory / "stdout.txt").open("w") as stdout, (directory / "stderr.txt").open("w") as stderr:
        subprocess.run([str(julia), "--startup-file=no", "--project=" + str(script.parent), str(script), str(config)],
                       cwd=root, env=env, stdout=stdout, stderr=stderr, check=True, timeout=900)
    native_path = directory / "native/atm.nc"
    native = read_agni_boundary(native_path)
    return native, {"configuration": file_provenance(config), "native_output": file_provenance(native_path), **aerosol_inputs}


def couple_epoch(cfg, epoch: dict, state: dict, *, root: Path, julia: Path, output: Path,
                 max_iterations: int, relaxation: float, tolerances: dict) -> dict:
    keys = {"temperature_k", "co2_partition_relative", "co2_native_relative",
            "surface_pressure_relative", "max_vmr_absolute"}
    if (set(tolerances) != keys or any(not isfinite(v) or v <= 0 for v in tolerances.values())
            or max_iterations < 1 or not 0 < relaxation <= 1):
        raise ValueError("Require explicit positive coupling tolerances, iteration cap and relaxation")
    heat = float(state["internal_heat_flux_w_m2"])
    if not isfinite(heat) or heat < 0 or not state["interior_source"].strip():
        raise ValueError("Require explicit native interior heat and provenance")
    root, julia, script, engine, inputs = agni_context(root, julia)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"epoch": epoch, "scenario": cfg.name, "state": state, "engine": engine,
              "inputs": inputs, "tolerances": tolerances, "relaxation": relaxation,
              "max_iterations": max_iterations, "converged": False, "history": [],
              "limitations": ["One-epoch conditional surface mixed-layer equilibrium.",
                              "Fixed background gas mass, alkalinity, salinity and liquid-water assumption.",
                              "Near-surface CO2 is approximated using lowest AGNI cell VMR and surface pressure.",
                              "Native condensation can change the atmospheric inventory; mismatches are reported, not corrected silently.",
                              "Blackbody stellar radiation and existing AGNI spectral/physics options.",
                              "No deep-ocean, time evolution, circulation or global stability certification."]}
    write_json(output / "summary.json", report)
    temperature = float(state["temperature_k"])
    for i in range(max_iterations):
        candidate = partition_carbon(cfg, {**state, "temperature_k": temperature})
        vmr = candidate_vmr(state, candidate["atmosphere"]["co2_vmr"])
        iteration = output / f"iteration_{i:03d}"
        iteration.mkdir()
        native, evidence = run_agni_boundary(cfg, epoch, root=root, julia=julia, script=script,
                                             directory=iteration, heat=heat, vmr=vmr,
                                             pressure_pa=candidate["atmosphere"]["pressure_pa"],
                                             temperature=temperature)
        node = {"iteration": i, "carbonate": candidate, "native": native,
                **evidence}
        report["history"].append(node)
        write_json(output / "summary.json", report)
        updated = partition_carbon(cfg, {**state, "temperature_k": native["temperature_k"]})
        node["residuals"] = residuals(candidate, native, updated, vmr)
        node["carbonate_at_native_temperature"] = updated
        report["converged"] = all(node["residuals"][k] <= tolerances[k] for k in keys)
        write_json(output / "summary.json", report)
        if report["converged"]:
            return report
        temperature += relaxation * (native["temperature_k"] - temperature)
    raise RuntimeError("Climate–carbonate coupling did not meet declared tolerances; see summary.json")
