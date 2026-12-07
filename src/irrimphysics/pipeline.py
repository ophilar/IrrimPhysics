from __future__ import annotations

import shutil
from dataclasses import asdict
from pathlib import Path

from irrimphysics.analysis import boolean_intervals
from irrimphysics.config import load_scenario, resolve_repo_path
from irrimphysics.coupling import couple_stellar_interior
from irrimphysics.engines.rows import run_rows
from irrimphysics.engines.command import run_command
from irrimphysics.engines.vplanet_inputs import write_vplanet_interior_case
from irrimphysics.engines.vplanet_output import find_forward_file, load_interior_history
from irrimphysics.io import write_csv, write_json
from irrimphysics.physics.epochs import select_physical_epochs
from irrimphysics.physics.escape import atmosphere_jeans_screens
from irrimphysics.physics.moon import moon_stability_screen
from irrimphysics.physics.planet import planet_metrics, rocky_radius_fractional_residual
from irrimphysics.physics.stellar import load_mesa_history
from irrimphysics.provenance import (
    engine_provenance, executable_provenance, file_provenance, python_provenance,
)


def _run(command: list[str], cwd: Path) -> None:
    run_command(command, cwd, capture_output=False).check()


def run_forward(
    scenario_path: str | Path,
    *,
    repo_root: str | Path | None = None,
    run_vplanet: bool = True,
) -> dict:
    root = Path(repo_root or Path.cwd()).resolve()
    scenario_path = resolve_repo_path(scenario_path, root)
    cfg = load_scenario(scenario_path)
    inputs = {
        "scenario": file_provenance(scenario_path),
        "mesa_track": file_provenance(resolve_repo_path(cfg.star.mesa_track, root)),
    }
    runtime = {**engine_provenance(root), "python": python_provenance()}
    out = resolve_repo_path(cfg.execution.output_root, root)
    out.mkdir(parents=True, exist_ok=True)

    stellar = load_mesa_history(cfg, root)
    write_csv(
        out / "stellar_history.csv",
        [
            {
                "age_yr": s.age_yr,
                "stellar_mass_solar": s.mass_solar,
                "stellar_radius_solar": s.radius_solar,
                "stellar_luminosity_solar": s.luminosity_solar,
                "effective_temperature_k": s.effective_temperature_k,
                "semimajor_axis_au": s.semimajor_axis_au,
                "irradiance_earth": s.irradiance_earth,
            }
            for s in stellar
        ],
    )

    work = out / "work" / "vplanet"
    vpl_in = write_vplanet_interior_case(
        cfg, work, stop_time_years=stellar[-1].age_yr
    )
    vplanet_artifact = None
    if run_vplanet:
        executable = shutil.which("vplanet")
        if not executable:
            raise RuntimeError("vplanet executable not found; bootstrap engines first")
        vplanet_artifact = executable_provenance(Path(executable))
        _run([vplanet_artifact["path"], vpl_in.name], work)

    forward = find_forward_file(work, cfg.name)
    interior = load_interior_history(forward)
    coupled = couple_stellar_interior(cfg, stellar, interior)
    write_csv(out / "coupled_history.csv", coupled)

    epochs = select_physical_epochs(
        stellar,
        cfg.climate.epoch_flux_targets_earth,
        deduplication_years=cfg.climate.epoch_deduplication_years,
    )
    write_json(out / "epochs.json", epochs)

    pm = planet_metrics(cfg)
    rows_result = None
    if cfg.interior.total_iron_weight_fraction_percent is not None:
        rows_result = asdict(
            run_rows(
                root / "vendor" / "rows",
                mass_earth=cfg.planet.mass_earth,
                total_iron_weight_fraction_percent=cfg.interior.total_iron_weight_fraction_percent,
                water_mass_fraction=cfg.planet.water_mass_fraction,
            )
        )

    summary = {
        "scenario": cfg.name,
        "planet": asdict(pm),
        "rocky_mass_radius_fractional_residual_screen": rocky_radius_fractional_residual(
            cfg.planet.mass_earth, cfg.planet.radius_earth
        ),
        "rows_interior_structure": rows_result,
        "moon": asdict(moon_stability_screen(cfg)),
        "jeans_escape_screens_1000K": [asdict(x) for x in atmosphere_jeans_screens(cfg)],
        "stellar": {
            "final_age_gyr": stellar[-1].age_yr / 1e9,
            "final_mass_solar": stellar[-1].mass_solar,
            "final_semimajor_axis_au": stellar[-1].semimajor_axis_au,
            "peak_irradiance_earth": max(x.irradiance_earth for x in stellar),
            "max_stellar_radius_solar": max(x.radius_solar for x in stellar),
        },
        "subsurface_ocean": {
            "possible_any": any(bool(x["subsurface_ocean_screen"]) for x in coupled),
            "screen_intervals_gyr": boolean_intervals(
                coupled,
                time_key="age_yr",
                state_key="subsurface_ocean_screen",
                time_scale=1e9,
            ),
        },
        "epochs_file": str(out / "epochs.json"),
        "provenance": {
            **runtime,
            "inputs": inputs,
            "vplanet_output": file_provenance(forward),
            "vplanet_executed": run_vplanet,
            "vplanet_executable_path": vplanet_artifact["path"] if vplanet_artifact else None,
            "vplanet_executable_sha256": vplanet_artifact["sha256"] if vplanet_artifact else None,
        },
        "limitations": [
            "Rocky mass-radius relation is a screening relation, not a layered interior solver.",
            "Ice shell is conductive; convection and detailed H2O phase boundaries are not yet solved.",
            "Jeans escape is a thermal screen; hydrodynamic/XUV escape requires an XUV history.",
            "Moon tidal evolution runs only when a moon candidate is supplied.",
        ],
    }
    write_json(out / "summary.json", summary)
    return summary
