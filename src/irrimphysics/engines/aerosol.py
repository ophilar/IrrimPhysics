"""Consume the DustPhysics SOCRATES band contract without importing its runtime.

Prescribed layer particle mass mixing ratios and air columns. Optical-depth
diagnostic only; AGNI and ExoPlaSim retain ownership of radiative transfer.
"""
import json
from math import isfinite
from pathlib import Path

from irrimphysics.provenance import file_provenance


def evaluate_column(bands_path, spectrum, column_path, output):
    optics = json.loads(Path(bands_path).read_text(encoding="utf-8"))
    if optics["schema"] != "dustphysics.socrates-bands.v1":
        raise ValueError("Unsupported DustPhysics band contract")
    inputs = {name: file_provenance(Path(path)) for name, path in
              (("bands", bands_path), ("spectrum", spectrum), ("column", column_path))}
    if optics["spectrum_sha256"] != inputs["spectrum"]["sha256"]:
        raise ValueError("Band data does not match the selected climate spectrum")
    layers = json.loads(Path(column_path).read_text(encoding="utf-8"))
    if not layers or not optics["bands"]:
        raise ValueError("Require nonempty column and bands")
    for index, band in enumerate(optics["bands"], 1):
        a, s, g = (band[k] for k in ("absorption_m2_kg", "scattering_m2_kg", "asymmetry"))
        lo, hi = (band[k] for k in ("wavelength_min_m", "wavelength_max_m"))
        if (band["band"] != index or not all(isfinite(x) for x in (a, s, g, lo, hi))
                or min(a, s) < 0 or not -1 <= g <= 1 or not 0 < lo < hi):
            raise ValueError("Nonphysical or unordered band data")
    result = []
    for layer in layers:
        mass_air = layer["air_column_kg_m2"]
        mixing = layer["aerosol_mass_mixing_ratio_kg_kg"]
        if not all(isfinite(x) for x in (mass_air, mixing)) or mass_air <= 0 or not 0 <= mixing <= 1:
            raise ValueError("Invalid prescribed atmospheric layer")
        particle_mass = mass_air * mixing
        rows = []
        for band in optics["bands"]:
            a = particle_mass * band["absorption_m2_kg"]
            s = particle_mass * band["scattering_m2_kg"]
            if not all(isfinite(x) for x in (a, s, a+s)):
                raise ValueError("Nonrepresentable optical depth")
            rows.append({"band": band["band"], "tau_absorption": a, "tau_scattering": s,
                         "tau_extinction": a+s, "single_scattering_albedo": s/(a+s) if a+s else None,
                         "asymmetry": band["asymmetry"] if s else None})
        result.append({"air_column_kg_m2": mass_air, "aerosol_column_kg_m2": particle_mass,
                       "bands": rows})
    report = {"schema": "irrimphysics.aerosol-column.v1", "inputs": inputs,
              "weighting": optics["weighting"], "layers": result,
              "scope": "Prescribed aerosol optical depth; not a solved climate or aerosol history"}
    with Path(output).open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report
