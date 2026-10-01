from __future__ import annotations

import csv
from pathlib import Path
import matplotlib.pyplot as plt

path = Path("outputs/aethel/stellar_orbit_history.csv")
rows = list(csv.DictReader(path.open(encoding="utf-8")))
age = [float(r["age_yr"]) / 1e9 for r in rows]

series = [
    ("stellar_mass_solar", "Stellar mass (M_sun)", "stellar_mass.png"),
    ("stellar_luminosity_solar", "Stellar luminosity (L_sun)", "stellar_luminosity.png"),
    ("semimajor_axis_au", "Aethel orbit (AU)", "aethel_orbit.png"),
    ("irradiance_earth", "Incident flux (Earth = 1)", "aethel_irradiance.png"),
]
out = Path("outputs/aethel")
for key, ylabel, filename in series:
    values = [float(r[key]) for r in rows]
    fig = plt.figure(figsize=(8, 5))
    ax = fig.add_subplot(111)
    ax.plot(age, values)
    ax.set_xlabel("System age (Gyr)")
    ax.set_ylabel(ylabel)
    ax.set_title(ylabel + " through stellar evolution")
    fig.tight_layout()
    fig.savefig(out / filename, dpi=160)
    plt.close(fig)
