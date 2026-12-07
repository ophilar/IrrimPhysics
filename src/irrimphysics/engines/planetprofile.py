"""Qualification of the native PlanetProfile Europa interior model."""
from __future__ import annotations

import math
import os
from pathlib import Path
import subprocess


def inspect_profile(path: Path) -> dict:
    """Read the physical summary from PlanetProfile's native profile file."""
    with path.open(encoding="utf-8") as stream:
        label = stream.readline().strip()
        key, sep, value = stream.readline().partition("=")
        if not sep or key.strip() != "nHeadLines":
            raise ValueError("Missing PlanetProfile header length")
        header = {}
        for _ in range(int(value) - 3):
            key, sep, value = stream.readline().partition("=")
            if not sep:
                raise ValueError("Truncated PlanetProfile header")
            header[key.strip()] = value.strip()
        if not stream.readline().strip().startswith("P (MPa)") or not stream.readline().strip():
            raise ValueError("Missing PlanetProfile layer data")
    fields = ("R_m", "M_kg", "Mtot_kg", "Cmeasured", "CuncertaintyLower",
              "CuncertaintyUpper", "CMR2mean", "zb_km", "D_km", "MH2O_kg", "Mocean_kg",
              "Psurf_MPa", "Tsurf_K", "qSurf_Wm2")
    data = {key: float(header[key]) for key in fields}
    if not all(math.isfinite(v) for v in data.values()):
        raise ValueError("Nonfinite PlanetProfile summary")
    if (min(data[k] for k in ("R_m", "M_kg", "Mtot_kg", "MH2O_kg", "Mocean_kg", "zb_km", "D_km")) <= 0
            or data["zb_km"] + data["D_km"] >= data["R_m"] / 1000
            or min(data["CuncertaintyLower"], data["CuncertaintyUpper"]) < 0
            or not 0 < data["CMR2mean"] < 1
            or data["Psurf_MPa"] < 0 or data["Tsurf_K"] <= 0):
        raise ValueError("Invalid ocean-world profile summary")
    return {"label": label, "engine_version": header["PlanetProfile version"],
            "physical_summary": data,
            "relative_mass_residual": data["Mtot_kg"] / data["M_kg"] - 1,
            "within_input_moi_interval": (
                data["Cmeasured"] - data["CuncertaintyLower"] <= data["CMR2mean"]
                <= data["Cmeasured"] + data["CuncertaintyUpper"])}


REFERENCE_COMMAND = """from pathlib import Path
from PlanetProfile.Main import RunPPfile, configParams
configParams.CALC_NEW = True
configParams.NO_SAVEFILE = False
configParams.SKIP_PLOTS = True
configParams.SKIP_INDUCTION = True
configParams.SKIP_GRAVITY = True
planet, params = RunPPfile('Europa', 'PPEuropa.py', Params=configParams)
if not planet.Do.VALID:
    raise RuntimeError('PlanetProfile rejected the reference model')
Path('profile_path.txt').write_text(str(Path(params.DataFiles.saveFile).resolve()), encoding='utf-8')
"""


def run_europa_reference(python: Path, output: Path) -> dict:
    """Launch the installed upstream model in a new run directory."""
    from irrimphysics.io import write_json
    from irrimphysics.provenance import file_provenance

    python = python.absolute()
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    # The upstream installation initializes a shared reference-data cache.
    # Each fresh run needs its own unmodified default configuration files.
    subprocess.run([str(python), "-m", "PlanetProfile.install"], cwd=output,
                   input="y\n", text=True, check=True, timeout=14400, env={**os.environ, "MPLBACKEND": "Agg"})
    subprocess.run([str(python), "-c", REFERENCE_COMMAND], cwd=output,
                   check=True, timeout=14400, env={**os.environ, "MPLBACKEND": "Agg"})
    profile = Path((output / "profile_path.txt").read_text(encoding="utf-8")).resolve(strict=True)
    if not profile.is_relative_to(output):
        raise ValueError("PlanetProfile output escaped the reference directory")
    result = {"case": "Europa default", **inspect_profile(profile),
              "profile": file_provenance(profile),
              "body_input": file_provenance(output / "Europa" / "PPEuropa.py"),
              "python": str(python),
              "limitations": ["MoI is a model input constraint, not independent validation.",
                              "This reference is a static interior, not a thermal evolution or circulation simulation.",
                              "External EOS data and solver versions require independent provenance before scientific promotion."]}
    write_json(output / "reference_summary.json", result)
    return result
