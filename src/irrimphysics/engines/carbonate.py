"""Finite atmosphere–surface ocean carbon partition using native PyCO2SYS."""
from __future__ import annotations

from importlib.metadata import version
from math import isfinite, pi
from scipy.optimize import brentq

from irrimphysics.constants import R_EARTH
from irrimphysics.engines.volcanism import ATOMIC_MASS
from irrimphysics.physics.planet import planet_metrics

PA_PER_ATM = 101325.0
M_C = ATOMIC_MASS["C"]
M_CO2 = M_C + 2 * ATOMIC_MASS["O"]


def atmosphere_state(carbon_kg, background_kg, background_molar_mass, gravity, area):
    """Well-mixed thin atmospheric column, with conserved non-CO2 gas mass."""
    co2_moles = carbon_kg / M_C
    co2_mass = co2_moles * M_CO2
    other_moles = background_kg / background_molar_mass
    pressure = gravity * (background_kg + co2_mass) / area
    vmr = co2_moles / (co2_moles + other_moles)
    return {"pressure_pa": pressure, "co2_partial_pressure_pa": pressure * vmr,
            "co2_vmr": vmr, "mean_molar_mass_kg_mol":
            (background_kg + co2_mass) / (co2_moles + other_moles)}


def partition_carbon(cfg, state: dict) -> dict:
    import PyCO2SYS as pyco2

    keys = ("mobile_carbon_kg", "mixed_ocean_solution_kg", "background_gas_kg",
            "background_molar_mass_kg_mol", "temperature_k", "salinity",
            "alkalinity_umol_kg")
    v = {key: float(state[key]) for key in keys}
    if not all(isfinite(x) and x > 0 for x in v.values()) or not state["source"].strip():
        raise ValueError("Require positive finite inventories and explicit physical sources")
    if state["earth_like_seawater_confirmed"] is not True:
        raise ValueError("Require a qualified Earth-like surface seawater composition")
    temp_c = v["temperature_k"] - 273.15
    # Lueker et al. (2000), option 10, documented temperature/salinity domain.
    if not 2 < temp_c < 35 or not 19 < v["salinity"] < 43:
        raise ValueError("Outside Lueker seawater temperature/salinity calibration")
    lo, hi = map(float, state["atmospheric_carbon_fraction_bracket"])
    if not 0 < lo < hi <= 1:
        raise ValueError("Require an explicit positive carbon-fraction root bracket")
    metrics = planet_metrics(cfg)
    area = 4 * pi * (cfg.planet.radius_earth * R_EARTH)**2
    total = v["mobile_carbon_kg"]
    ocean_mass = v["mixed_ocean_solution_kg"]

    def evaluate(fraction):
        atmospheric = total * fraction
        gas = atmosphere_state(atmospheric, v["background_gas_kg"],
                               v["background_molar_mass_kg_mol"], metrics.gravity_m_s2, area)
        result = pyco2.sys(
            par1=v["alkalinity_umol_kg"], par2=gas["co2_partial_pressure_pa"] / PA_PER_ATM * 1e6,
            par1_type=1, par2_type=4, salinity=v["salinity"], temperature=temp_c,
            pressure=0, pressure_atmosphere=gas["pressure_pa"] / PA_PER_ATM,
            opt_k_carbonic=10, opt_pH_scale=1,
        )
        aqueous = {k: float(result[k]) for k in
                   ("dic", "pH_total", "bicarbonate", "carbonate", "aqueous_CO2",
                    "saturation_calcite", "saturation_aragonite")}
        if not all(isfinite(x) for x in aqueous.values()) or any(
            aqueous[k] < 0 for k in aqueous if k != "pH_total"
        ):
            raise ValueError("Invalid native carbonate equilibrium")
        ocean_carbon = aqueous["dic"] * 1e-6 * ocean_mass * M_C
        return atmospheric, ocean_carbon, gas, aqueous

    def residual(fraction):
        atm, ocean, _, _ = evaluate(fraction)
        return (atm + ocean - total) / total

    if residual(lo) * residual(hi) > 0:
        raise ValueError("Carbon partition root is not bracketed by supplied bounds")
    root = brentq(residual, lo, hi, xtol=1e-14, rtol=1e-12)
    atm, ocean, gas, aqueous = evaluate(root)
    closure = atm + ocean - total
    if abs(closure) > total * 1e-8:
        raise ArithmeticError("Carbon equilibrium failed numerical inventory closure")
    return {"scenario": cfg.name, "state": state, "engine_version": version("PyCO2SYS"),
            "atmospheric_carbon_kg": atm, "ocean_carbon_kg": ocean, "carbon_closure_kg": closure,
            "atmosphere": gas, "surface_ocean": aqueous,
            "native_options": {"opt_k_carbonic": 10, "opt_pH_scale": 1, "pressure_dbar": 0},
            "limitations": ["Conditional surface-ocean equilibrium with fixed alkalinity, salinity, temperature and background gas.",
                            "Only atmospheric CO2 and dissolved inorganic carbon are counted.",
                            "No precipitation, deep-ocean mixing, mineral buffering, biology or transport is simulated.",
                            "Earth seawater solute ratios and native equilibrium constants require planetary calibration.",
                            "Elevated atmospheric pressure and high CO2 remain separate model applicability checks.",
                            "The result supplies candidate climate and weathering inputs, not a converged coupled climate."]}
