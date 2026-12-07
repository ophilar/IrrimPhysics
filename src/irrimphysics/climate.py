from __future__ import annotations

import json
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
    (output_dir / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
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
