from __future__ import annotations

import csv
from pathlib import Path

import matplotlib.pyplot as plt


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _plot(x, y, xlabel: str, ylabel: str, title: str, path: Path) -> None:
    fig = plt.figure(figsize=(8, 5))
    ax = fig.add_subplot(111)
    ax.plot(x, y)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def plot_forward_outputs(output_root: str | Path) -> list[Path]:
    out = Path(output_root)
    plots = out / "plots"
    plots.mkdir(parents=True, exist_ok=True)

    stellar = _read(out / "stellar_history.csv")
    age = [float(r["age_yr"]) / 1e9 for r in stellar]
    products = []

    specs = [
        ("stellar_luminosity_solar", "Luminosity (L_sun)", "Stellar luminosity", "stellar_luminosity.png"),
        ("semimajor_axis_au", "Semimajor axis (AU)", "Aethel orbital expansion", "orbit.png"),
        ("irradiance_earth", "Incident flux (Earth=1)", "Aethel irradiation", "irradiance.png"),
        ("effective_temperature_k", "Stellar effective temperature (K)", "Stellar effective temperature", "stellar_teff.png"),
    ]
    for key, ylabel, title, filename in specs:
        path = plots / filename
        _plot(age, [float(r[key]) for r in stellar], "System age (Gyr)", ylabel, title, path)
        products.append(path)

    coupled = _read(out / "coupled_history.csv")
    cage = [float(r["age_yr"]) / 1e9 for r in coupled]
    specs2 = [
        ("internal_heat_flux_w_m2", "Internal heat flux (W/m²)", "Interior heat flux", "internal_heat_flux.png"),
        ("conductive_ice_shell_m", "Conductive ice shell (m)", "Ice-shell screening thickness", "ice_shell.png"),
        ("frozen_boundary_temperature_k", "Frozen-boundary temperature (K)", "Frozen-boundary temperature", "frozen_boundary_temperature.png"),
    ]
    for key, ylabel, title, filename in specs2:
        path = plots / filename
        _plot(cage, [float(r[key]) for r in coupled], "System age (Gyr)", ylabel, title, path)
        products.append(path)

    return products
