from __future__ import annotations

import csv
import json
import re
from math import isfinite
from pathlib import Path

import numpy as np

from irrimphysics.config import ScenarioConfig
from irrimphysics.constants import R_EARTH, S0
from irrimphysics.physics.planet import planet_metrics


def _load_coupled(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    ages: list[float] = []
    heat: list[float] = []
    with Path(path).open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ages.append(float(row["age_yr"]))
            heat.append(float(row["internal_heat_flux_w_m2"]))
    if not ages:
        raise ValueError(f"No coupled history rows in {path}")
    return np.asarray(ages), np.asarray(heat)


def write_agni_config(
    cfg: ScenarioConfig,
    epoch: dict,
    coupled_history: str | Path,
    path: str | Path,
    *,
    repo_root: str | Path = ".",
    output_directory: Path | None = None,
) -> Path:
    ages, heat = _load_coupled(coupled_history)
    age = float(epoch["age_yr"])
    if (not np.isfinite(ages).all() or not np.isfinite(heat).all()
            or np.any(np.diff(ages) < 0) or np.any(heat < 0)
            or not np.isfinite(age) or not ages[0] <= age <= ages[-1]):
        raise ValueError("Invalid or uncovered AGNI interior heat history")
    q_int = float(np.interp(age, ages, heat))

    h2o = cfg.climate.agni.initial_h2o_vmr
    dry_scale = 1.0 - h2o
    vmr = {
        species: frac * dry_scale for species, frac in cfg.atmosphere.dry_vmr.items()
    }
    vmr["H2O"] = h2o
    root = Path(repo_root).resolve()
    kind, direction = epoch["kind"], epoch.get("direction", "state")
    if any(not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", token)
           for token in (kind, direction)):
        raise ValueError("Invalid epoch identifier")
    outdir = output_directory or (root / cfg.execution.output_root / "agni" /
        f"{kind}_{direction}_{age}")
    return write_agni_state(cfg, epoch, path, output_directory=outdir, q_int=q_int,
                            vmr=vmr, surface_pressure_bar=cfg.atmosphere.surface_pressure_bar,
                            initial_temperature_k=290.0)


def write_agni_state(cfg: ScenarioConfig, epoch: dict, path: str | Path, *,
                     output_directory: Path, q_int: float, vmr: dict[str, float],
                     surface_pressure_bar: float, initial_temperature_k: float,
                     aerosol_mmr: float | None = None) -> Path:
    """Shared native AGNI configuration for explicit candidate boundary states."""
    metrics = planet_metrics(cfg)
    agni = cfg.climate.agni
    if (not vmr or any(not isinstance(k, str) or not k or not k.isascii()
                       or any(ord(ch) < 32 or ord(ch) == 127 for ch in k)
                       for k in vmr)
            or any(not isfinite(v) or not 0 <= v <= 1 for v in vmr.values())
            or abs(sum(vmr.values()) - 1) > 1e-6):
        raise ValueError("Invalid AGNI gas composition")
    if (not all(isfinite(v) for v in (q_int, surface_pressure_bar, initial_temperature_k,
                                      float(epoch["irradiance_earth"]), float(epoch["effective_temperature_k"])))
            or q_int < 0 or surface_pressure_bar <= 0 or initial_temperature_k <= 0
            or float(epoch["irradiance_earth"]) < 0 or float(epoch["effective_temperature_k"]) <= 0):
        raise ValueError("Invalid AGNI boundary state")
    vmr_text = ", ".join(f"{json.dumps(k)}={v:.12g}" for k, v in vmr.items())
    outdir = output_directory.resolve()
    config_path = Path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)

    if aerosol_mmr is not None and (not isfinite(aerosol_mmr) or not 0 < aerosol_mmr <= 1):
        raise ValueError("Require explicit positive aerosol mass mixing ratio")
    aerosol_table = ("\n[composition.aerosols.dust]\n    method = \"mon\"\n    mmr = "
                     + str(aerosol_mmr) + "\n") if aerosol_mmr is not None else ""
    aerosol_enabled = "true" if aerosol_mmr is not None else "false"
    content = f"""title = {json.dumps(f"{cfg.name} {epoch['kind']}", ensure_ascii=False)}

[planet]
    tmp_surf         = {initial_temperature_k}
    instellation     = {S0 * float(epoch['irradiance_earth'])}
    albedo_b         = 0.0
    s0_fact          = 0.25
    zenith_angle     = 60.0
    surface_material = "greybody"
    albedo_s         = {agni.surface_albedo}
    radius           = {cfg.planet.radius_earth * R_EARTH}
    gravity          = {metrics.gravity_m_s2}
    flux_int         = {q_int}
    roughness        = 1.0e-4
    wind_speed       = 10.0
    skin_k           = 2.0
    skin_d           = 0.01
    tmp_magma        = 1700.0
    star_Teff        = {float(epoch['effective_temperature_k'])}

[files]
    input_sf   = "vendor/agni/res/spectral_files/Dayspring/16/Dayspring.sf"
    input_star = "blackbody"
    output_dir = {json.dumps(outdir.as_posix(), ensure_ascii=False)}

[composition]
    p_surf      = {surface_pressure_bar}
    p_top       = 1e-5
    vmr_dict    = {{ {vmr_text} }}
    condensates = ["H2O"]
{aerosol_table}
[execution]
    clean_output  = true
    verbosity     = 1
    max_steps     = 300
    max_runtime   = 600
    num_levels    = {agni.num_levels}
    solution_type = 3
    solver        = "newton"
    dx_max        = 50.0
    initial_state = ["dry", "sat", "H2O"]
    linesearch    = 2
    easy_start    = true
    grey_start    = true
    converge_atol = 1.0
    converge_rtol = 1e-2
    converge_type = 2
    perturb_all   = true

[physics]
    chemistry       = false
    continua        = true
    rayleigh        = true
    aerosol         = {aerosol_enabled}
    cloud           = false
    overlap_method  = "ee"
    real_gas        = false
    thermo_funct    = true
    sensible_heat   = true
    conduction      = true
    latent_heat     = true
    convection      = true
    convection_crit = "s"
    rainout         = true
    oceans          = true
    coldtrap        = true
    demixing        = false
    evap_efficiency = 0.05
    grey_lw         = 1e-4
    grey_sw         = 1e-5

[plots]
    at_runtime      = false
    temperature     = false
    fluxes          = false
    contribution    = false
    optical_depth   = false
    emission        = false
    albedo          = false
    mixing_ratios   = false
    animate         = false
    height          = false
    cloud           = false
    aerosol_optics  = false
"""
    config_path.write_text(content, encoding="utf-8")
    return config_path


def write_selected_agni_configs(
    cfg: ScenarioConfig,
    epochs: list[dict],
    coupled_history: str | Path,
    directory: str | Path,
    *,
    repo_root: str | Path = ".",
) -> list[Path]:
    directory = Path(directory)
    paths: list[Path] = []
    for i, epoch in enumerate(epochs):
        if epoch["kind"] != "flux_crossing":
            continue
        value = float(epoch.get("target", i))
        if not isfinite(value):
            raise ValueError("Invalid flux crossing target")
        target = str(value).replace(".", "_")
        paths.append(
            write_agni_config(
                cfg,
                epoch,
                coupled_history,
                directory / f"epoch_{i:02d}_{target}.toml",
                repo_root=repo_root,
                output_directory=Path(repo_root).resolve() / cfg.execution.output_root / "agni" /
                    f"epoch_{i:02d}_{target}",
            )
        )
    return paths
