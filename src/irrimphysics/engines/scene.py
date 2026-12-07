"""Export physical input to the sole renderer owned by DustPhysics."""
import json
from math import isfinite
from pathlib import Path

from irrimphysics.config import load_scenario
from irrimphysics.constants import R_EARTH
from irrimphysics.provenance import file_provenance


def export_planet_scene(scenario, epoch, profile, optics, output):
    """Bind the simulated scenario radius and explicitly supplied optical state.

    Spectral gas optics and particle densities are inputs, never inferred from
    broadband climate albedo or fabricated from missing atmospheric data.
    DustPhysics owns native scene validation and rendering.
    """
    scenario, epoch, profile, optics, output = map(Path,(scenario,epoch,profile,optics,output))
    cfg = load_scenario(scenario)
    state = json.loads(profile.read_text(encoding="utf-8"))
    particles = json.loads(optics.read_text(encoding="utf-8"))
    if particles["schema"] != "dustphysics.aerosol-optics.v1":
        raise ValueError("Require the canonical DustPhysics aerosol optics contract")
    fields = {"outer_altitude_m","particle_density_kg_m3","spectral",
              "stellar_direction","camera","angular","sources"}
    if set(state) != fields or not isinstance(state["sources"],dict) or not state["sources"]:
        raise ValueError("Require explicit scene fields and physical source paths")
    sources = {}
    for name,path in state["sources"].items():
        actual = (profile.parent / path).resolve(strict=True)
        sources[name] = file_provenance(actual)
    altitude = state.pop("outer_altitude_m")
    radius = cfg.planet.radius_earth*R_EARTH
    if not isfinite(altitude) or altitude<=0 or not isfinite(radius+altitude):
        raise ValueError("Require positive atmosphere top altitude")
    if [r["wavelength_m"] for r in state["spectral"]] != [r["wavelength_m"] for r in particles["spectral"]]:
        raise ValueError("Require exact physical and particle wavelength alignment")
    state.pop("sources")
    inputs = {k:file_provenance(v) for k,v in (("scenario",scenario),("epoch",epoch),
                                              ("profile",profile),("optics",optics))}
    report = {"schema":"dustphysics.spherical-scene.v1",
              "radius_m":radius,"outer_radius_m":radius+altitude,
              **state,"optics_sha256":inputs["optics"]["sha256"],
              "provenance":{"inputs":inputs,"physical_sources":sources},
              "epoch":json.loads(epoch.read_text(encoding="utf-8"))}
    with output.open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
    return report
