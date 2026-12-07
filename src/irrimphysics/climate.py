from __future__ import annotations

import json
from math import isfinite
from pathlib import Path

from irrimphysics.analysis import write_climate_analysis
from irrimphysics.config import ScenarioConfig
from irrimphysics.constants import S0
from irrimphysics.physics.planet import planet_metrics


def load_epochs(path: str | Path) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def exoplasim_partial_pressures(cfg: ScenarioConfig) -> dict[str, float]:
    return {
        species: cfg.atmosphere.partial_pressure_bar(species)
        for species in cfg.atmosphere.dry_vmr
    }


def run_exoplasim_epoch(cfg: ScenarioConfig, epoch: dict, output_dir: str | Path, *, aerosol=None) -> dict:
    import exoplasim as exo

    output_dir = Path(output_dir)
    if aerosol is not None:
        from irrimphysics.engines.aerosol import safe_native_path
        output_dir = safe_native_path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=aerosol is None)
    metrics = planet_metrics(cfg)
    exocfg = cfg.climate.exoplasim
    pp = exoplasim_partial_pressures(cfg)

    if aerosol is not None:
        # The native aerosol transport assumes one dominant gas; refuse a mismatch.
        supported = {"N2", "O2", "CO2", "H2"}
        if any(v > 0 for k, v in pp.items() if k not in supported):
            raise ValueError("Aerosol climate requires supported native gas composition")
        bulk = aerosol["bulk"]
        if pp.get(bulk, 0) <= 0 or pp[bulk] < max(pp.values()):
            raise ValueError("Aerosol bulk gas must match the dominant atmospheric species")

    model = exo.Model(
        workdir=str(output_dir / "work"),
        modelname=f"{cfg.name}_{epoch['kind']}_{epoch.get('target','')}".replace(".", "_"),
        resolution=exocfg.resolution,
        layers=exocfg.layers,
        ncpus=exocfg.ncpus,
        outputtype=".npz",
    )
    aerosol_kwargs, aerosol_inputs = {}, {}
    if aerosol is not None:
        from irrimphysics.engines.aerosol import stage_exoplasim_aerosol
        aerosol_kwargs, aerosol_inputs = stage_exoplasim_aerosol(aerosol, Path(model.workdir))
    model.configure(
        flux=S0 * float(epoch["irradiance_earth"]),
        startemp=None if aerosol is not None else float(epoch["effective_temperature_k"]),
        pH2=pp.get("H2", 0.0) if aerosol is not None else None,
        pN2=pp.get("N2", 0.0),
        pO2=pp.get("O2", 0.0),
        pCO2=pp.get("CO2", 0.0),
        pressurebroaden=True,
        gravity=metrics.gravity_m_s2,
        radius=cfg.planet.radius_earth,
        rotationperiod=cfg.planet.rotation_period_days,
        eccentricity=cfg.planet.eccentricity,
        obliquity=cfg.planet.obliquity_deg,
        fixedorbit=True,
        aquaplanet=True,
        seaice=True,
        orography=0.0,
        snapshots=0,
        **aerosol_kwargs,
    )
    balanced = model.runtobalance(
        threshold=exocfg.balance_threshold,
        baseline=20,
        maxyears=exocfg.max_years,
        minyears=exocfg.min_years,
        crashifbroken=True,
        clean=True,
    )
    ts = model.gethistory("ts", mean=True)
    temp_k = float(ts[-1])
    if not isfinite(temp_k) or temp_k <= 0:
        raise ValueError("Invalid native surface temperature")
    result = {
        "epoch": epoch,
        "balanced": bool(balanced),
        "years_run": int(model.currentyear),
        "surface_temperature_k_final": temp_k,
        "surface_temperature_c_final": temp_k - 273.15,
        "surface_liquid_temperature_screen": 273.15 <= temp_k <= 373.15,
    }
    if aerosol is not None and aerosol["mmr"] > 0:
        import numpy as np
        native = model.get(-1)
        try:
            mmr = np.asarray(native.variables["mmr"][:])
        finally:
            native.close()
        if not mmr.size or not np.isfinite(mmr).all() or np.any(mmr < 0) or not np.any(mmr > 0):
            raise RuntimeError("Native ExoPlaSim aerosol transport was not demonstrated")
        result["aerosol"] = {**aerosol_inputs, "source_mmr": aerosol["mmr"],
                             "minimum_mmr_last": float(mmr.min()), "maximum_mmr_last": float(mmr.max())}
    elif aerosol is not None:
        result["aerosol"] = {**aerosol_inputs, "source_mmr": 0.0, "radiation_enabled": False}
    (output_dir / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    return result


def run_selected_exoplasim_epochs(
    cfg: ScenarioConfig, epochs: list[dict], output_root: str | Path
) -> list[dict]:
    results = []
    output_root = Path(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    for i, epoch in enumerate(epochs):
        if epoch["kind"] != "flux_crossing":
            continue
        results.append(
            run_exoplasim_epoch(cfg, epoch, output_root / f"epoch_{i:02d}")
        )
    (output_root / "summary.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )
    write_climate_analysis(results, output_root / "analysis.json")
    return results


def compare_aerosol_epochs(clear, aerosol):
    """Compare matched, balanced native runs; preserve unbalanced evidence."""
    if clear["epoch"] != aerosol["epoch"]:
        raise ValueError("Climate epochs differ")
    if clear["aerosol"]["source_mmr"] != 0 or aerosol["aerosol"]["source_mmr"] <= 0:
        raise ValueError("Require a clear control and positive aerosol source")
    for key in ("manifest", "constants", "star", "star_hr"):
        if clear["aerosol"][key]["sha256"] != aerosol["aerosol"][key]["sha256"]:
            raise ValueError("Aerosol comparison inputs differ: " + key)
    if type(clear["balanced"]) is not bool or type(aerosol["balanced"]) is not bool:
        raise ValueError("Require native balance flags")
    t0, t1 = (run["surface_temperature_k_final"] for run in (clear, aerosol))
    if not all(isfinite(t) and t > 0 for t in (t0, t1)):
        raise ValueError("Invalid native temperature")
    qualified = clear["balanced"] and aerosol["balanced"]
    return {"both_balanced": qualified,
            "final_year_temperature_difference_k": t1 - t0 if qualified else None,
            "clear": clear, "aerosol": aerosol,
            "scope": "Matched final-year global mean surface temperature; not a forcing or uncertainty estimate"}


def run_exoplasim_aerosol_pair(cfg, epoch, output, *, aerosol):
    """Run the two native cases with one scenario and one input bundle."""
    from irrimphysics.engines.aerosol import safe_native_path
    from irrimphysics.provenance import python_provenance

    if not isfinite(aerosol["mmr"]) or not 0 < aerosol["mmr"] <= 1:
        raise ValueError("Paired run requires positive aerosol source mixing ratio")
    output = safe_native_path(output)
    output.mkdir(parents=True, exist_ok=False)
    clear = run_exoplasim_epoch(cfg, epoch, output / "clear", aerosol={**aerosol, "mmr": 0.})
    dusty = run_exoplasim_epoch(cfg, epoch, output / "aerosol", aerosol=aerosol)
    report = compare_aerosol_epochs(clear, dusty)
    report["scenario"] = cfg.model_dump(mode="json")
    report["bulk"] = aerosol["bulk"]
    report["timestep_minutes"] = aerosol["timestep_minutes"]
    report["python"] = python_provenance()
    with (output / "comparison.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report
