"""Export a converged AGNI lower column with explicit diffusion treatment."""
from __future__ import annotations

import csv
from math import isfinite
from pathlib import Path

import numpy as np

from irrimphysics.io import write_json
from irrimphysics.provenance import file_provenance


def build_column(p, r, temperature, pl, rl, kzz, surface_temperature, gas_names, gas_vmr,
                 *, kzz_floor_m2_s, diffusion_source):
    """Return a surface-anchored centre-level profile without upper extrapolation."""
    p, r, temperature, pl, rl, kzz = map(lambda x: np.asarray(x, dtype=float),
                                        (p, r, temperature, pl, rl, kzz))
    x = np.asarray(gas_vmr, dtype=float)
    n = p.size
    if (p.ndim != 1 or n < 2 or r.shape != (n,) or temperature.shape != (n,)
            or any(a.shape != (n+1,) for a in (pl, rl, kzz))
            or x.shape != (len(gas_names), n) or not gas_names
            or len(set(gas_names)) != len(gas_names)
            or any(not name or any(c.isspace() for c in name) for name in gas_names)
            or any(not np.isfinite(a).all() for a in (p,r,temperature,pl,rl,kzz,x))
            or any(np.any(a <= 0) for a in (p,r,temperature,pl,rl))
            or np.any(kzz < 0) or np.any(x < 0)
            or not np.allclose(x.sum(axis=0), 1, atol=1e-6, rtol=0)
            or not isfinite(surface_temperature) or surface_temperature <= 0
            or not isfinite(kzz_floor_m2_s) or kzz_floor_m2_s <= 0
            or not diffusion_source.strip()):
        raise ValueError("Invalid AGNI structure, composition or specified diffusion floor")
    if np.all(np.diff(pl) > 0):
        p, r, temperature = p[::-1], r[::-1], temperature[::-1]
        pl, rl, kzz, x = pl[::-1], rl[::-1], kzz[::-1], x[:, ::-1]
    if (np.any(np.diff(pl) >= 0) or np.any(np.diff(rl) <= 0)
            or np.any(np.diff(p) >= 0) or np.any(np.diff(r) <= 0)
            or np.any(p >= pl[:-1]) or np.any(p <= pl[1:])
            or np.any(r <= rl[:-1]) or np.any(r >= rl[1:])):
        raise ValueError("Native cell centres must lie inside ordered interfaces")
    # AGNI supplies Kzz on interfaces and can return zero in stable layers.
    # Interpolate the native values in log pressure, then apply only the
    # explicitly supplied positive physical mixing floor.
    centre_kzz = np.interp(np.log(p), np.log(pl[::-1]), kzz[::-1])
    native_kzz = np.r_[kzz[0], centre_kzz]
    final_kzz = np.maximum(native_kzz, kzz_floor_m2_s)
    structure = {"pressure_pa": np.r_[pl[0], p], "radius_m": np.r_[rl[0], r],
                 "temperature_k": np.r_[surface_temperature, temperature],
                 "kzz_m2_s": final_kzz}
    # No native surface gas point: the deepest cell provides the explicit
    # boundary approximation. Do not normalize or fabricate trace gases.
    gases = {name: np.r_[x[i,0], x[i]] for i,name in enumerate(gas_names)}
    return structure, gases, {"native_zero_diffusion_levels": int(np.count_nonzero(native_kzz == 0)),
                               "floor_applied_levels": int(np.count_nonzero(final_kzz > native_kzz)),
                               "diffusion_floor_m2_s": kzz_floor_m2_s,
                               "diffusion_source": diffusion_source}


def native_thermophysical_state(path: Path, *, include_escape_fields=False):
    """Read native thermodynamic cells in file order, with no artificial diffusion floor."""
    from netCDF4 import Dataset

    with Dataset(path) as ds:
        ds.set_auto_chartostring(False)
        def native(name):
            a = ds[name][...]
            if np.ma.is_masked(a):
                raise ValueError(f"Masked native AGNI value: {name}")
            return np.asarray(a)
        if any(native(k).item() not in (b"y", "y") for k in ("solved", "converged")):
            raise ValueError("Require a converged native AGNI solution")
        gas = ds["gases"]
        chars = np.moveaxis(native("gases"), gas.dimensions.index("ngases"), 0)
        names = [b"".join(row.tolist()).decode("ascii").strip(" \x00") for row in chars]
        x = ds["x_gas"]
        vmr = np.transpose(native("x_gas"),
                           (x.dimensions.index("ngases"), x.dimensions.index("nlev_c")))
        state = {k: native(k) for k in ("p","r","tmp","pl","rl")}
        if include_escape_fields:
            state.update(Kzz=native("Kzz"),tmp_surf=float(native("tmp_surf").item()))
    p,r,t,pl,rl=(state[k] for k in ("p","r","tmp","pl","rl"))
    n=p.size
    if (p.ndim!=1 or n<1 or r.shape!=(n,) or t.shape!=(n,)
            or pl.shape!=(n+1,) or rl.shape!=(n+1,) or not names
            or len(set(names))!=len(names) or any(not name or any(v.isspace() for v in name) for name in names)
            or vmr.shape!=(len(names),n)
            or not all(np.isfinite(a).all() for a in (p,r,t,pl,rl,vmr))
            or any(np.any(a<=0) for a in (p,r,t,pl,rl)) or np.any(vmr<0)
            or not np.allclose(vmr.sum(axis=0),1.,atol=1e-6,rtol=0)):
        raise ValueError("Invalid native thermophysical state")
    if not ((np.all(np.diff(rl)>0) and np.all(np.diff(pl)<0)) or
            (np.all(np.diff(rl)<0) and np.all(np.diff(pl)>0))):
        raise ValueError("Invalid native interface ordering")
    if (np.any(r<=np.minimum(rl[:-1],rl[1:])) or np.any(r>=np.maximum(rl[:-1],rl[1:]))
            or np.any(p<=np.minimum(pl[:-1],pl[1:])) or np.any(p>=np.maximum(pl[:-1],pl[1:]))):
        raise ValueError("Native centres must lie inside layer interfaces")
    return state,names,vmr


def read_native_column(path: Path, *, kzz_floor_m2_s: float, diffusion_source: str):
    state,names,vmr=native_thermophysical_state(path,include_escape_fields=True)
    return build_column(*(state[k] for k in ("p","r","tmp","pl","rl","Kzz")),
                        state["tmp_surf"],names,vmr,kzz_floor_m2_s=kzz_floor_m2_s,
                        diffusion_source=diffusion_source)


def export_optical_state(path: Path, output: Path):
    """Portable exact native state for monochromatic opacity providers."""
    import json
    state,names,vmr=native_thermophysical_state(path)
    report={"schema":"irrimphysics.native-optical-state.v1","native":file_provenance(path),
            "layer_order":"native file order","pressure_pa":state["p"].tolist(),
            "temperature_k":state["tmp"].tolist(),"radius_m":state["r"].tolist(),
            "radius_edges_m":state["rl"].tolist(),"pressure_edges_pa":state["pl"].tolist(),
            "mole_fractions":{name:vmr[i].tolist() for i,name in enumerate(names)},
            "scope":"Native AGNI thermophysical state; no opacity model, composition normalization or extrapolation"}
    with Path(output).open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
    return report


def export_column(path: Path, output: Path, *, kzz_floor_m2_s: float, diffusion_source: str) -> dict:
    structure, gases, diagnostic = read_native_column(path, kzz_floor_m2_s=kzz_floor_m2_s,
                                                       diffusion_source=diffusion_source)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    profile = output / "escape_profile.csv"
    with profile.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow([*structure, *(f"vmr_{g}" for g in gases)])
        writer.writerows(zip(*structure.values(), *gases.values(), strict=True))
    column = output / "photochem_column.txt"
    np.savetxt(column, np.column_stack(((structure["radius_m"]-structure["radius_m"][0])/1e3,
                                       structure["pressure_pa"]/1e5, structure["temperature_k"],
                                       structure["kzz_m2_s"]*1e4)),
               header="altitude_km pressure_bar temperature_K Kzz_cm2_s")
    report = {"input": file_provenance(path), "escape_profile": file_provenance(profile),
              "photochem_column": file_provenance(column), "diffusion": diagnostic,
              "levels": int(structure["pressure_pa"].size),
              "surface_pressure_pa": float(structure["pressure_pa"][0]),
              "top_pressure_pa": float(structure["pressure_pa"][-1]),
              "limitations": ["AGNI lower-atmosphere equilibrium, not an independently solved thermosphere.",
                              "Surface VMR uses deepest cell; Kzz floor is prescribed.",
                              "No upper extrapolation or photochemical speciation performed.",
                              "ZEPHYRUS native upper extension and flags require independent review."]}
    write_json(output / "summary.json", report)
    return report
