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


def safe_native_path(path):
    """Pinned climate engines interpolate paths into native shell scripts."""
    import re
    path = Path(path).resolve()
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", str(path)):
        raise ValueError("Native aerosol run paths must use simple filesystem characters")
    return path


def stage_agni_aerosol(bundle, spectrum, directory):
    import shutil
    bundle = Path(bundle)
    directory = safe_native_path(directory)
    data = json.loads((bundle / "bands.json").read_text(encoding="utf-8"))
    if data["schema"] != "dustphysics.socrates-bands.v1" or data["agni_reference_density_kg_m3"] != 1000:
        raise ValueError("Require DustPhysics native AGNI normalization")
    if data["spectrum_sha256"] != file_provenance(spectrum)["sha256"]:
        raise ValueError("Aerosol and AGNI spectral files differ")
    companion = Path(str(spectrum) + "_k")
    if data.get("spectrum_k_sha256") != (file_provenance(companion)["sha256"] if companion.is_file() else None):
        raise ValueError("Aerosol and AGNI correlated-k files differ")
    source = bundle / "dust.mon"
    if data["agni_mon_sha256"] != file_provenance(source)["sha256"]:
        raise ValueError("DustPhysics monochromatic data fingerprint mismatch")
    directory.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source, directory / "dust.mon")
    return {"aerosol_manifest": file_provenance(bundle / "bands.json"),
            "aerosol_mon": file_provenance(directory / "dust.mon")}


def read_agni_dust(path, prescribed_mmr):
    """Read the exact species and method from AGNI's native NetCDF output."""
    import numpy as np
    from netCDF4 import Dataset

    with Dataset(path) as ds:
        ds.set_auto_chartostring(False)
        def names(name):
            var = ds[name]
            data = var[...]
            if np.ma.is_masked(data):
                raise ValueError("Masked native AGNI aerosol names")
            data = np.moveaxis(np.asarray(data), var.dimensions.index("naeros"), 0)
            return [b"".join(row.tolist()).decode("ascii").strip(" \x00") for row in data]
        species = names("aerosols")
        if species.count("dust") != 1:
            raise ValueError("Native AGNI dust species is missing or duplicated")
        index = species.index("dust")
        if names("aer_method")[index] != "mon":
            raise ValueError("Native AGNI did not use the supplied monochromatic optics")
        values = {}
        for name in ("aer_mmr", "aer_kabs", "aer_ksca", "aer_asym"):
            var = ds[name]
            data = np.take(var[...], index, axis=var.dimensions.index("naeros"))
            if np.ma.is_masked(data) or not data.size or not np.isfinite(data).all():
                raise ValueError("Invalid native AGNI dust output: " + name)
            if name == "aer_asym":
                if np.any(np.abs(data) > 1):
                    raise ValueError("Nonphysical native AGNI asymmetry")
            elif np.any(data < 0):
                raise ValueError("Negative native AGNI dust output")
            values[name] = np.asarray(data)
        if prescribed_mmr is not None and not np.allclose(values["aer_mmr"], prescribed_mmr, rtol=1e-6, atol=0):
            raise RuntimeError("Native AGNI dust mass mixing ratio differs from the prescribed column")
        if not np.any(values["aer_kabs"] + values["aer_ksca"] > 0):
            raise RuntimeError("Native AGNI dust radiation was not demonstrated")
        return values


def run_agni_aerosol(cfg, epoch, state, root, julia, bundle, mmr, output):
    from irrimphysics.engines.climate_carbon import agni_context, run_agni_boundary
    root = safe_native_path(root)
    root, julia, script, engine, inputs = agni_context(root, julia)
    output = safe_native_path(output)
    output.mkdir(parents=True, exist_ok=False)
    native, evidence = run_agni_boundary(cfg, epoch, root=root, julia=julia, script=script,
        directory=output, heat=state["internal_heat_flux_w_m2"], vmr=state["vmr"],
        pressure_pa=state["pressure_pa"], temperature=state["temperature_k"],
        aerosol_bundle=bundle, aerosol_mmr=mmr)
    values = read_agni_dust(output / "native/atm.nc", mmr)
    report = {"engine": engine, "inputs": inputs, "evidence": evidence,
              "aerosol_mmr": mmr, "native": native,
              "native_aerosol": {name: {"minimum": float(v.min()), "maximum": float(v.max())}
                                  for name,v in values.items()}}
    with (output / "summary.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report


def stage_exoplasim_aerosol(plan, directory):
    import shutil
    directory = safe_native_path(directory)
    bundle, star = Path(plan["bundle"]), Path(plan["star"])
    hr = star.with_name(star.stem + "_hr.dat")
    manifest = bundle / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if data["schema"] != "dustphysics.exoplasim-aerosol.v1" or data["bands_um"] != [[0.3, 0.75], [0.75, 14.0]]:
        raise ValueError("Require native ExoPlaSim optical contract")
    sources = {"constants": bundle / "dustphysics.dat", "star": star, "star_hr": hr}
    for name, path in sources.items():
        if file_provenance(path)["sha256"] != data[name+"_sha256"]:
            raise ValueError(f"Aerosol {name} fingerprint mismatch")
    radius, density = data["radius_m"], data["density_kg_m3"]
    mmr, timestep = plan["mmr"], plan["timestep_minutes"]
    if (not all(isfinite(x) and x > 0 for x in (radius, density, timestep)) or not isfinite(mmr) or not 0 <= mmr <= 1
            or plan["bulk"] not in ("N2", "H2", "CO2")):
        raise ValueError("Invalid prescribed aerosol source or physical parameters")
    constants = list(map(float, sources["constants"].read_text().splitlines()[1:]))
    if constants != data["constants"] or len(constants) != 8:
        raise ValueError("Invalid native optical constants")
    for i in (0, 4):
        a, s, back, g = constants[i:i+4]
        if not all(isfinite(v) for v in (a,s,back,g)) or not 0 < s < a or not 0 <= back <= s or not -1 <= g <= 1:
            raise ValueError("Singular or invalid ExoPlaSim aerosol optics")
    targets = {"constants": directory / "dustphysics.dat", "star": directory / "duststar.dat",
               "star_hr": directory / "duststar_hr.dat"}
    for name, path in targets.items():
        with path.open("xb") as stream, sources[name].open("rb") as source:
            shutil.copyfileobj(source, stream)
    # Existing forward pipeline is an aquaplanet: native surface dust source would be zero.
    options = {"aerosol": mmr > 0, "aerorad": mmr > 0, "aerofile": "dustphysics.dat" if mmr > 0 else None,
               "starspec": str(targets["star"]), "apart": radius, "rhop": density,
               "asource": 1, "fcoeff": mmr, "aerobulk": {"N2": 1, "H2": 2, "CO2": 3}[plan["bulk"]],
               "timestep": timestep}
    return options, {"manifest": file_provenance(manifest), **{name: file_provenance(path) for name,path in targets.items()}}
