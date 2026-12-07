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


def _finish(fig, path):
    """Save a diagnostic without overwriting previous scientific evidence."""
    try:
        fig.tight_layout()
        with Path(path).open("xb") as stream:
            fig.savefig(stream, format="png", dpi=160)
    finally:
        plt.close(fig)
    return Path(path)


def plot_aerosol_report(source, output):
    """Plot versioned DustPhysics/IrrimPhysics results; no simulated values invented."""
    import json
    import numpy as np
    from irrimphysics.climate import compare_aerosol_epochs

    source, output = Path(source), Path(output)
    data = json.loads(source.read_text(encoding="utf-8"))
    schema = data.get("schema")
    if schema in ("dustphysics.aerosol-optics.v1", "dustphysics.socrates-bands.v1"):
        rows = data["spectral"] if schema.endswith("optics.v1") else data["bands"]
        spectral = schema.endswith("optics.v1")
        a, s, g = (np.asarray([r[key] for r in rows], dtype=float) for key in
                   ("absorption_m2_kg", "scattering_m2_kg", "asymmetry"))
        if (not a.size or not np.isfinite([a,s,g]).all() or np.any(a<0) or np.any(s<0)
                or np.any(np.abs(g)>1)):
            raise ValueError("Invalid aerosol optical data")
        x = np.asarray([r["wavelength_m"]*1e6 if spectral else r["band"] for r in rows])
        if not np.isfinite(x).all() or np.any(x<=0) or np.any(np.diff(x)<=0):
            raise ValueError("Invalid spectral coordinates")
        fig, axes = plt.subplots(3, 1, figsize=(8, 9), sharex=True)
        axes[0].plot(x, a, label="Absorption")
        axes[0].plot(x, s, label="Scattering")
        axes[0].plot(x, a+s, label="Extinction", linestyle="--")
        axes[0].set_ylabel("Mass coefficient (m²/kg)")
        axes[0].legend()
        if np.any(a+s > 0):
            axes[0].set_yscale("symlog", linthresh=float(np.min((a+s)[a+s>0]))/100)
        albedo = np.divide(s, a+s, out=np.full_like(s, np.nan), where=(a+s)>0)
        axes[1].plot(x, albedo)
        axes[1].set(ylabel="Single scattering albedo", ylim=(0,1))
        axes[2].plot(x, np.where(s>0,g,np.nan))
        axes[2].set(ylabel="Asymmetry g", ylim=(-1,1),
                    xlabel="Wavelength (µm)" if spectral else "Native spectral band index")
        if spectral:
            axes[2].set_xscale("log")
        fig.suptitle("Particle spectral optics" if spectral else
                     "SOCRATES band optics — "+data["weighting"])
    elif schema == "irrimphysics.aerosol-column.v1":
        layers = data["layers"]
        if not layers or not layers[0]["bands"]:
            raise ValueError("Empty aerosol column")
        bands = [b["band"] for b in layers[0]["bands"]]
        if any([b["band"] for b in layer["bands"]] != bands for layer in layers):
            raise ValueError("Inconsistent column spectral bands")
        tau = np.asarray([[b["tau_extinction"] for b in layer["bands"]] for layer in layers])
        mass = np.asarray([layer["aerosol_column_kg_m2"] for layer in layers])
        if not np.isfinite(tau).all() or np.any(tau<0) or not np.isfinite(mass).all() or np.any(mass<0):
            raise ValueError("Invalid column data")
        fig, axes = plt.subplots(1, 2, figsize=(10, 6), width_ratios=(3,1))
        im = axes[0].imshow(tau, aspect="auto", interpolation="nearest", origin="upper")
        axes[0].set(xlabel="Native band index", ylabel="Input layer index",
                    xticks=range(len(bands)), xticklabels=bands)
        fig.colorbar(im, ax=axes[0], label="Extinction optical depth")
        axes[1].plot(mass, np.arange(len(layers)), marker=".")
        axes[1].set(xlabel="Aerosol column (kg/m²)", ylabel="Input layer index",
                    ylim=(len(layers)-0.5,-0.5))
        fig.suptitle("Prescribed atmospheric aerosol column — input order")
    elif "clear" in data and "aerosol" in data:
        comparison = compare_aerosol_epochs(data["clear"], data["aerosol"])
        runs = [comparison["clear"], comparison["aerosol"]]
        fig, ax = plt.subplots(figsize=(7,5))
        temps = [r["surface_temperature_k_final"] for r in runs]
        labels = ["Clear control", "Aerosol"]
        for i, r in enumerate(runs):
            ax.scatter(i, temps[i], s=70)
            ax.annotate(f"{temps[i]:.2f} K; {r['years_run']} yr", (i,temps[i]),
                        xytext=(0,10), textcoords="offset points", ha="center")
        ax.set(xticks=[0,1], xticklabels=labels, ylabel="Final-year global mean temperature (K)",
               xlim=(-0.5,1.5))
        delta = comparison["final_year_temperature_difference_k"]
        ax.set_title(f"Balanced pair: ΔT = {delta:+.3f} K" if delta is not None else
                     "Unbalanced pair — diagnostic temperatures only")
        ax.margins(y=.3)
    else:
        raise ValueError("Unsupported aerosol report")
    return _finish(fig, output)


def plot_exoplasim_field(source, output, *, variable, time_index, level_index=None):
    """Plot one actual native NPZ time sample on its longitude/latitude grid."""
    import numpy as np

    if variable not in ("ts", "mmr"):
        raise ValueError("Select surface temperature ts or aerosol mass mixing ratio mmr")
    with np.load(source, allow_pickle=False) as ds:
        lon, lat = (np.asarray(ds[k], dtype=float) for k in ("lon","lat"))
        raw = np.asarray(ds[variable], dtype=float)
        time = np.asarray(ds["time"], dtype=float)
        if (lon.ndim!=1 or lat.ndim!=1 or time.ndim!=1 or
                not all(np.isfinite(v).all() for v in (lon,lat,time)) or
                not lon.size or not lat.size or not time.size or
                np.any(np.abs(lat)>90) or len(np.unique(lon%360))!=len(lon) or
                len(np.unique(lat))!=len(lat)):
            raise ValueError("Invalid native coordinate grid")
        if raw.shape[0]!=len(time) or raw.shape[-2:]!=(len(lat),len(lon)):
            raise ValueError("Native field dimensions do not match coordinates")
        if not 0<=time_index<len(time):
            raise ValueError("Native time index out of range")
        if variable=="ts":
            if raw.ndim!=3 or level_index is not None:
                raise ValueError("Surface temperature requires a time/lat/lon field")
            field = raw[time_index]
            label = "Surface temperature (K)"
            level_label = ""
        else:
            if raw.ndim!=4 or level_index is None or not 0<=level_index<raw.shape[1]:
                raise ValueError("Aerosol mass mixing ratio requires an explicit valid level index")
            field = raw[time_index,level_index]
            label = "Aerosol mass mixing ratio (kg/kg)"
            level_label = f", level index {level_index}"
        if not np.isfinite(field).all() or np.any(field<0) or (variable=="ts" and np.any(field==0)):
            raise ValueError("Nonphysical native field")
    x = (lon+180)%360-180
    ix, iy = np.argsort(x), np.argsort(lat)
    fig, ax = plt.subplots(figsize=(10,5))
    im = ax.pcolormesh(x[ix], lat[iy], field[np.ix_(iy,ix)], shading="auto")
    fig.colorbar(im, ax=ax, label=label)
    ax.set(xlabel="Longitude (degrees)", ylabel="Latitude (degrees)",
           title=f"{label} — native time index {time_index}{level_label}",
           xlim=(-180,180), ylim=(-90,90))
    return _finish(fig, output)
