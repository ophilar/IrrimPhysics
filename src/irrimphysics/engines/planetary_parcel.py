"""Qualify a finite chemical parcel against planetary elemental stocks."""
from __future__ import annotations

from math import fsum, isfinite, pi
from fractions import Fraction
from irrimphysics.physics.reservoirs import inventory_residual

from irrimphysics.constants import R_EARTH
from irrimphysics.physics.planet import planet_metrics
from irrimphysics.engines.closed_parcel import phase_balance

PHASE_NAMES = ("gas", "aqueous", "solid")
PA_PER_ATM = 101325.0


def project_phases(parcel, inventory, *, reservoirs, molar_masses, copies,
                   gravity, area, element_rtol):
    """Compare a replicated surface parcel to an independent ledger snapshot."""
    if (set(reservoirs) != set(PHASE_NAMES) or reservoirs["gas"] != "atmosphere"
            or len(set(reservoirs.values())) != 3 or "space" in reservoirs.values()
            or not set(reservoirs.values()).issubset(inventory)):
        raise ValueError("Require distinct atmospheric, aqueous and solid reservoirs")
    if (not all(isfinite(x) and x > 0 for x in (copies,gravity,area))
            or not isfinite(element_rtol) or not 0 < element_rtol < 1):
        raise ValueError("Invalid scaling, gravity, area or tolerance")
    elements = set(inventory["atmosphere"])
    if (not elements or set(molar_masses) != elements
            or set(parcel["element_balance"]) != elements
            or any(set(v) != elements for v in inventory.values())
            or any(not isfinite(v) or v < 0 for m in inventory.values() for v in m.values())
            or any(not isfinite(v) or v <= 0 for v in molar_masses.values())):
        raise ValueError("Require a complete common elemental basis")
    candidate = {r: {} for r in reservoirs.values()}
    residual = {}
    for e in sorted(elements):
        before=sum(Fraction(inventory[r][e]) for r in reservoirs.values())
        row = parcel["element_balance"][e]
        phases = row["phase_mol"]
        values = {f"{e}_{p}": phases[p] for p in (*PHASE_NAMES,"other")}
        values[f"{e}_total"] = row["total_mol"]
        expected=float(before/Fraction(copies)/Fraction(molar_masses[e]))
        phase_balance(values,{e:expected},relative=element_rtol,absolute_mol=0)
        for p,r in reservoirs.items():
            candidate[r][e] = phases[p]*molar_masses[e]*copies
        difference=inventory_residual((candidate[r][e] for r in reservoirs.values()),(before,))
        if abs(difference)>Fraction(element_rtol)*before:
            raise ValueError(f"Scaled elemental inventory does not close: {e}")
        residual[e]=float(difference)
    gas_mass = fsum(candidate["atmosphere"].values())
    hydro = gas_mass*gravity/area
    native = float(parcel["gas_pressure_atm"])*PA_PER_ATM
    if not all(isfinite(x) and x > 0 for x in (hydro,native)):
        raise ValueError("Require positive finite atmospheric pressure")
    pressure_residual = abs(native-hydro)/hydro
    return {"candidate_inventory_kg": {**inventory,**candidate},
            "redistribution_kg": {r:{e:candidate[r][e]-inventory[r][e] for e in elements}
                                  for r in candidate},
            "element_residual_kg": residual,"gas_mass_kg":gas_mass,
            "hydrostatic_pressure_pa":hydro,"native_pressure_pa":native,
            "pressure_relative_residual":pressure_residual}


def require_pressure_match(result, pressure_rtol):
    if not isfinite(pressure_rtol) or not 0 < pressure_rtol < 1:
        raise ValueError("Invalid pressure tolerance")
    if result["pressure_relative_residual"] > pressure_rtol:
        raise ValueError("Chemical headspace pressure does not match hydrostatic column")
    return result


def reconcile_phases(parcel, inventory, *, pressure_rtol, **kwargs):
    return require_pressure_match(project_phases(parcel, inventory, **kwargs), pressure_rtol)


def parcel_projection(cfg, parcel, ledger, plan):
    age = float(plan["age_yr"])
    nodes = [node for node in ledger["history"] if node["age_yr"] == age]
    if not isfinite(age) or age < 0 or len(nodes) != 1:
        raise ValueError("Require exactly one ledger snapshot at the specified age")
    area = 4*pi*(cfg.planet.radius_earth*R_EARTH)**2
    patch = float(plan["parcel_area_m2"])
    if not isfinite(patch) or not 0 < patch <= area or not plan["source"].strip():
        raise ValueError("Require explicit representative surface parcel area and source")
    inventory = nodes[0]["inventory_kg"]
    totals = ledger["initial_element_totals_kg"]
    tol = float(plan["element_relative_tolerance"])
    if set(totals) != set(inventory["atmosphere"]) or any(
        not isfinite(v) or v < 0 or abs(inventory_residual((m[e] for m in inventory.values()),(v,)))>Fraction(tol)*Fraction(v)
        for e,v in totals.items()
    ):
        raise ValueError("Ledger snapshot violates initial elemental totals")
    result = project_phases(parcel,inventory,reservoirs=plan["reservoirs"],
        molar_masses=plan["element_molar_mass_kg_mol"],copies=area/patch,
        gravity=planet_metrics(cfg).gravity_m_s2,area=area,element_rtol=tol)
    return {**result,"scenario":cfg.name,"age_yr":age,"plan":plan,"parcel_copies":area/patch,
            "limitations":["Conditional identical surface parcels and constant gravity.",
                           "Pressure match is necessary, not proof of global equilibrium.",
                           "Molar masses must match the native database and ledger convention.",
                           "Reports a candidate redistribution; the authoritative ledger is unchanged.",
                           "No depth-dependent ocean chemistry, transport or climate feedback solved."]}


def qualify_parcel(cfg, parcel, ledger, plan):
    return require_pressure_match(parcel_projection(cfg, parcel, ledger, plan),
                                  float(plan["pressure_relative_tolerance"]))
