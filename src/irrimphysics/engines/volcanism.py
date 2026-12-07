"""Native VolcGases fluxes for explicit magma production histories."""
from __future__ import annotations

from copy import deepcopy
from math import isfinite, fsum
from pathlib import Path

# Native gas_production output order; standard atomic molar masses in kg/mol.
GASES = ("H2O", "H2", "CO2", "CO", "CH4")
ATOMIC_MASS = {"H": 1.008e-3, "C": 12.011e-3, "O": 15.999e-3}
STOICHIOMETRY = ((2, 0, 1), (2, 0, 0), (0, 1, 2), (0, 1, 1), (4, 1, 0))


def elemental_fluxes(gas_mol_s) -> dict[str, float]:
    values = [float(v) for v in gas_mol_s]
    if len(values) != len(GASES) or any(not isfinite(v) or v < 0 for v in values):
        raise ValueError("Invalid native volcanic gas production")
    return {e: mass * fsum(v * n[i] for v, n in zip(values, STOICHIOMETRY, strict=True))
            for i, (e, mass) in enumerate(ATOMIC_MASS.items())}


def volcanic_transfers(event: dict) -> dict:
    from VolcGases.functions import gas_production

    names = ("temperature_k", "pressure_bar", "oxygen_fugacity_bar", "co2_mass_fraction",
             "h2o_mass_fraction", "magma_kg_s")
    t, p, fo2, co2, h2o, magma = (float(event[n]) for n in names)
    if (any(not isfinite(v) or v <= 0 for v in (t, p, fo2, co2, h2o, magma))
            or co2 + h2o >= 1 or not event["source"].strip()):
        raise ValueError("Require physical eruption conditions, volatile fractions and magma production")
    gas = [float(v) * magma for v in gas_production(t, p, fo2, co2, h2o)]
    rates = elemental_fluxes(gas)
    h, c, o = (ATOMIC_MASS[e] for e in ("H", "C", "O"))
    feed = {"H": magma * h2o * 2*h / (2*h + o),
            "C": magma * co2 * c / (c + 2*o)}
    return {"inputs": event, "gas_mol_s": dict(zip(GASES, gas, strict=True)),
            "element_kg_s": rates, "feed_element_kg_s": feed,
            "feed_excess_kg_s": {e: max(0.0, rates[e] - v) for e, v in feed.items()},
            "transfers": [{"from": event["from"], "to": event["to"], "element": e,
                           "rate_kg_s": rate, "source": "VolcGases: " + event["source"]}
                          for e, rate in rates.items() if rate > 0]}


def expand_volcanism(problem: dict) -> tuple[dict, list[dict]]:
    """Expand explicit volcanic events into the existing elemental ledger contract."""
    expanded = deepcopy(problem)
    diagnostics = []
    for interval in expanded["intervals"]:
        for event in interval.pop("volcanism", []):
            result = volcanic_transfers(event)
            diagnostics.append({"end_age_yr": interval["end_age_yr"], **result})
            interval["transfers"].extend(result["transfers"])
    return expanded, diagnostics


def native_provenance() -> dict:
    from VolcGases import functions
    from irrimphysics.provenance import file_provenance, python_provenance

    return {"wrapper": file_provenance(Path(functions.__file__)),
            "native_library": file_provenance(Path(functions.libvolcgases._name)),
            "runtime": python_provenance()}


def eruption_pressure_screen(cfg) -> dict:
    """Use the shared hydrostatic candidate rather than assume Earth pressure."""
    from irrimphysics.physics.planet import planet_metrics

    metrics = planet_metrics(cfg)
    surface = cfg.atmosphere.surface_pressure_bar
    return {"surface_pressure_bar": surface,
            "uniform_water_depth_m": metrics.water_depth_m,
            "seafloor_pressure_bar": surface + metrics.basal_water_pressure_pa / 1e5}


def compare_eruption_pressures(cfg, event: dict) -> dict:
    """Isolate the pressure effect with unchanged supplied magma conditions.

    Neither endpoint is assumed to represent actual volcanism on the planet.
    Seafloor gas exsolution is not atmospheric injection.
    """
    pressures = eruption_pressure_screen(cfg)
    results = {}
    for label, key in (("surface", "surface_pressure_bar"),
                       ("seafloor", "seafloor_pressure_bar")):
        result = volcanic_transfers({**event, "pressure_bar": pressures[key]})
        # These are comparative calculations, never ledger transfers.
        results[label] = {k: v for k, v in result.items() if k != "transfers"}
    ratios = {}
    for gas in GASES:
        surface = results["surface"]["gas_mol_s"][gas]
        floor = results["seafloor"]["gas_mol_s"][gas]
        ratios[gas] = floor / surface if surface > 0 else None
    return {"scenario": cfg.name, "pressures": pressures, "cases": results,
            "seafloor_to_surface_gas_flux_ratio": ratios,
            "engine": native_provenance(),
            "limitations": [
                "Uniform water/ice layer and constant gravity; replace with qualified interior pressure profile when available.",
                "Identical supplied temperature, absolute oxygen fugacity, composition and magma production isolate pressure sensitivity.",
                "Etna-like melt solubility model; native calibration at the supplied pressure needs qualification.",
                "Exsolution at the seafloor is not flux to the atmosphere; ocean chemistry and transport mediate delivery.",
                "No melt-production, tectonic or climate feedback is inferred.",
            ]}
