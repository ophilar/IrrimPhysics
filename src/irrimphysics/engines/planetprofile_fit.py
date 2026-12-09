"""Budgeted, quasi-static inverse search with the native PlanetProfile solver."""
from __future__ import annotations

from copy import deepcopy
from math import exp, isfinite
from itertools import product
import random
from time import perf_counter
from pathlib import Path
import json
import runpy

from scipy.optimize import differential_evolution

from irrimphysics.engines.planetprofile_epoch import compare_targets
from irrimphysics.fit.scenario import MetricRange

TARGET_FIELDS = ("M_kg", "R_m", "MH2O_kg", "Psurf_MPa", "Tsurf_K", "qSurf_Wm2")


def validate_grid(grid: dict) -> tuple[list[float], list[float], dict[str, float]]:
    if set(grid) != {"Tb_K", "wOcean_ppt", "absolute_tolerances"}:
        raise ValueError("Specify Tb_K, wOcean_ppt and absolute_tolerances")
    tb = sorted(set(float(v) for v in grid["Tb_K"]))
    salt = sorted(set(float(v) for v in grid["wOcean_ppt"]))
    tolerances = {k: float(v) for k, v in grid["absolute_tolerances"].items()}
    if (not tb or not salt or any(not isfinite(v) or v <= 0 for v in tb)
            or any(not isfinite(v) or v < 0 for v in salt)
            or set(tolerances) != set(TARGET_FIELDS)
            or any(not isfinite(v) or v <= 0 for v in tolerances.values())):
        raise ValueError("Require finite physical candidates and positive absolute tolerances for every target")
    return tb, salt, tolerances


def score_targets(targets: dict, actual: dict, tolerances: dict) -> dict:
    residuals = compare_targets(targets, actual)
    violations = {
        k: MetricRange(k, k, -tolerances[k], tolerances[k], tolerances[k]).violation(
            {k: r["residual"]}) for k, r in residuals.items()
    }
    return {"residuals": residuals, "violations": violations,
            "objective": sum(v * v for v in violations.values()),
            "within_tolerances": all(v == 0 for v in violations.values())}


def select_shared_salinity(trials: list[dict], ages: list[float]) -> dict | None:
    """Choose one shared salinity and the best valid basal temperature per epoch."""
    best = None
    for salt in sorted({t["wOcean_ppt"] for t in trials}):
        selected = []
        for age in ages:
            valid = [t for t in trials if t["wOcean_ppt"] == salt
                     and t["age_yr"] == age and t["valid"]]
            if not valid:
                break
            selected.append(min(valid, key=lambda t: t["objective"]))
        if len(selected) != len(ages):
            continue
        score = sum(t["objective"] for t in selected)
        candidate = {"wOcean_ppt": salt, "epochs": selected, "objective": score,
                     "within_tolerances": all(t["within_tolerances"] for t in selected)}
        if best is None or score < best["objective"]:
            best = candidate
    return best


def search_grid(tb, salt, ages, evaluate, *, max_evaluations=None, seed=0,
                initial_coordinate=None):
    """Explore the explicit grid; cache native calls independently per epoch."""
    total = len(tb) * len(salt) * len(ages)
    if max_evaluations is not None and max_evaluations < len(ages):
        raise ValueError("Evaluation budget must cover at least one complete candidate")
    cache = {}

    class StopSearch(Exception):
        pass

    def trial(salinity, age, temperature):
        key = (salinity, age, temperature)
        if key not in cache:
            if max_evaluations is not None and len(cache) >= max_evaluations:
                raise StopSearch("evaluation_budget")
            cache[key] = evaluate(salinity, age, temperature)
        return cache[key]

    if max_evaluations is None or max_evaluations >= total:
        for salinity in salt:
            for age in ages:
                for temperature in tb:
                    trial(salinity, age, temperature)
        reason = "grid_exhausted"
    else:
        def objective(indices):
            salinity = salt[int(indices[0])]
            selected = [trial(salinity, age, tb[int(i)])
                        for age, i in zip(ages, indices[1:], strict=True)]
            if not all(t["valid"] for t in selected):
                return float("inf")
            score = sum(t["objective"] for t in selected)
            if all(t["within_tolerances"] for t in selected):
                raise StopSearch("tolerances_met")
            return score

        try:
            options = {} if initial_coordinate is None else {"x0": initial_coordinate}
            if initial_coordinate is not None:
                objective(initial_coordinate)
            result = differential_evolution(
                objective, [(0, len(salt) - 1)] + [(0, len(tb) - 1)] * len(ages),
                integrality=True, seed=seed, maxiter=max_evaluations, polish=False,
                **options,
            )
            reason = "optimizer_stopped: " + str(result.message)
        except StopSearch as stop:
            reason = str(stop)
    return list(cache.values()), reason


def qualify_single_epoch(tb, salt, age, evaluate, tolerances, *,
                         max_evaluations, seed, prior_variance, propose):
    """Compare actual native calls, stopping each policy at measured feasibility.

    Invalid native results spend budget and remove that coordinate; they
    contribute no fabricated Gaussian residual. This is a single-epoch
    qualification, not a multi-epoch production search implementation.
    """
    if (type(max_evaluations) is not int or not 1 <= max_evaluations < len(tb) * len(salt)
            or len(tb) * len(salt) > 4096 or not isfinite(prior_variance)
            or prior_variance <= 0):
        raise ValueError("Require explicit positive prior and sub-catalogue native-call budget (grid <= 4096)")
    catalogue = tuple(product(range(len(salt)), range(len(tb))))
    initial = random.Random(seed).choice(catalogue)
    # Stable randomized ordering supplies a cold start after invalid-only calls.
    cold_order = list(catalogue)
    random.Random(seed).shuffle(cold_order)
    fields = tuple(sorted(tolerances))

    def covariance(a, b):
        scales = (max(1, len(salt)-1), max(1, len(tb)-1))
        return exp(-0.5 * sum((2*(x-y)/scale)**2
                             for x,y,scale in zip(a,b,scales,strict=True)))

    def native_trial(salinity, epoch, temperature):
        trial = evaluate(salinity, epoch, temperature)
        if (trial["wOcean_ppt"], trial["age_yr"], trial["Tb_K"]) != (salinity, epoch, temperature):
            raise ValueError("Native trial identity differs from requested coordinate")
        if trial["valid"]:
            residuals = trial["residuals"]
            if set(residuals) != set(fields):
                raise ValueError("Native residual channels differ from the qualification protocol")
            values = tuple(float(residuals[k]["residual"]) / tolerances[k] for k in fields)
            if not all(isfinite(v) for v in values):
                raise ValueError("Native constraint residual is nonfinite")
            if bool(trial["within_tolerances"]) != all(-1 <= v <= 1 for v in values):
                raise ValueError("Native tolerance verdict differs from measured residuals")
        return trial

    def summarize(method, trials, reason, elapsed):
        best = select_shared_salinity(trials, [age])
        return {"method": method, "actual_evaluations": len(trials),
                "invalid_evaluations": sum(not t["valid"] for t in trials),
                "first_feasible_evaluation": next((i for i,t in enumerate(trials,1)
                    if t["valid"] and t["within_tolerances"]), None),
                "best": best, "termination_reason": reason,
                "wall_seconds": elapsed, "trials": trials}

    start = perf_counter()
    native, reason = search_grid(tb, salt, [age], native_trial,
        max_evaluations=max_evaluations, seed=seed, initial_coordinate=initial)
    baseline = summarize("scipy_de", native, reason, perf_counter()-start)

    start = perf_counter()
    invalid = set()
    observations = []
    trials = []
    reason = "evaluation_budget"
    while len(trials) < max_evaluations:
        available = tuple(point for point in catalogue if point not in invalid)
        if not available:
            reason = "grid_exhausted"
            break
        cold = initial if not trials else next(p for p in cold_order if p in available)
        proposal = propose(available, observations, covariance,
            bounds=[(-1,1)] * len(fields), prior_means=[0.0] * len(fields),
            prior_variances=[prior_variance] * len(fields),
            evaluation_budget=max_evaluations-len(invalid),
            initial_index=available.index(cold), timeout_seconds=30)
        if proposal["stopping"]["shouldStop"]:
            reason = proposal["stopping"]["reason"]
            break
        key = proposal["coordinate"]
        if key not in available or key in {point for point,_ in observations}:
            raise ValueError("Shared proposal must be an unevaluated admitted coordinate")
        trial = native_trial(salt[key[0]], age, tb[key[1]])
        trials.append(trial)
        if not trial["valid"]:
            invalid.add(key)
            continue
        observations.append((key, tuple(
            float(trial["residuals"][k]["residual"]) / tolerances[k] for k in fields)))
        if trial["within_tolerances"]:
            reason = "tolerances_met"
            break
    vector = summarize("shared_constraints", trials, reason, perf_counter()-start)
    return {"scope": "native_single_epoch_qualification", "seed": seed,
            "initial_coordinate": {"wOcean_ppt": salt[initial[0]], "Tb_K": tb[initial[1]]},
            "max_evaluations_per_method": max_evaluations,
            "constraint_prior_variance": prior_variance, "runs": [baseline, vector]}


def fit_native_epochs(template: Path, epoch_files: list[Path], grid_file: Path, output: Path,
                      *, max_evaluations: int | None = None, seed: int = 0,
                      qualification_prior_variance: float | None = None,
                      qualification_repo_root: Path | None = None) -> dict:
    from irrimphysics.io import write_json
    from irrimphysics.provenance import file_provenance, python_provenance, verify_vendor_checkout, require_clean_checkout

    tb, salt, tolerances = validate_grid(json.loads(grid_file.read_text(encoding="utf-8")))
    epochs = [json.loads(p.read_text(encoding="utf-8")) for p in epoch_files]
    if not epochs:
        raise ValueError("Supply at least one epoch target file")
    ages = [float(e["age_yr"]) for e in epochs]
    if len(set(ages)) != len(ages) or any(not isfinite(a) or a < 0 for a in ages):
        raise ValueError("Require distinct finite nonnegative epochs")
    for epoch in epochs:
        targets = epoch["targets"]
        if set(targets) != set(TARGET_FIELDS) or any(not isfinite(v) for v in targets.values()):
            raise ValueError("Invalid epoch targets")
        for key in ("M_kg", "R_m", "MH2O_kg", "Psurf_MPa"):
            if targets[key] != epochs[0]["targets"][key]:
                raise ValueError("Epochs must describe the same bulk physical candidate")
        for key in ("scenario", "mesa_track", "interior_history"):
            if epoch["provenance"][key]["sha256"] != epochs[0]["provenance"][key]["sha256"]:
                raise ValueError("Epochs must share native input fingerprints")
    if not Path("UserConfigs/configPP.py").is_file():
        raise ValueError("Run from an initialized PlanetProfile workspace")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(output)

    qualification = qualification_prior_variance is not None
    if qualification != (qualification_repo_root is not None):
        raise ValueError("Qualification requires both explicit prior variance and repository root")
    if qualification:
        if len(ages) != 1 or max_evaluations is None:
            raise ValueError("Native qualification requires one epoch and an explicit call budget")
        if (not 1 <= max_evaluations < len(tb)*len(salt) or len(tb)*len(salt) > 4096
                or not isfinite(qualification_prior_variance) or qualification_prior_variance <= 0):
            raise ValueError("Invalid native qualification budget or prior")
        import fluxcommon_optimization as engine
        from subprocess import check_output
        root = qualification_repo_root.resolve(strict=True)
        revision = require_clean_checkout(root)
        if Path(__file__).read_bytes() != (root / "src/irrimphysics/engines/planetprofile_fit.py").read_bytes():
            raise ValueError("Installed native fitting code differs from pinned repository")
        vendor = root / "vendor/fluxcommon"
        pin = verify_vendor_checkout(vendor, "fluxcommon")
        installed = Path(engine.__file__).resolve().parent
        for filename in ("__init__.py", "index.js", "bridge.mjs", "package.json"):
            if (installed / filename).read_bytes() != (vendor / "packages/optimization" / filename).read_bytes():
                raise ValueError(f"Installed shared optimizer differs from pinned source: {filename}")
        engine_identity = {"irrimphysics_commit": revision, "fluxcommon_commit": pin,
                           "node_version": check_output(["node", "--version"], text=True, timeout=30).strip(),
                           "workspace_config": file_provenance(Path("UserConfigs/configPP.py"))}

    from PlanetProfile.Main import UpdateRun, configParams

    base = runpy.run_path(str(template.resolve(strict=True)))["Planet"]
    if base.Do.ICEIh_THICKNESS or base.Do.SPECIFY_ICEI_BOTTOM_PRESSURE:
        raise ValueError("Template must permit basal-temperature search")
    params = deepcopy(configParams)
    params.CALC_NEW = True
    params.NO_SAVEFILE = True
    params.SKIP_PLOTS = True
    params.SKIP_INDUCTION = True
    params.SKIP_GRAVITY = True
    targets_by_age = {float(e["age_yr"]): e["targets"] for e in epochs}

    def evaluate(salinity, age, temperature):
        target = targets_by_age[age]
        planet = deepcopy(base)
        planet.Bulk.M_kg = target["M_kg"]
        planet.Bulk.R_m = target["R_m"]
        planet.Bulk.Psurf_MPa = target["Psurf_MPa"]
        planet.Bulk.Tsurf_K = target["Tsurf_K"]
        planet, _ = UpdateRun(planet, deepcopy(params), changes={
            "Tb_K": temperature, "wOcean_ppt": salinity})
        trial = {"age_yr": age, "Tb_K": temperature,
                 "wOcean_ppt": salinity, "valid": bool(planet.Do.VALID)}
        if trial["valid"]:
            actual = {"Mtot_kg": float(planet.Mtot_kg), "R_m": float(planet.Bulk.R_m),
                      "MH2O_kg": float(planet.MH2O_kg), "Psurf_MPa": float(planet.Bulk.Psurf_MPa),
                      "Tsurf_K": float(planet.Bulk.Tsurf_K), "qSurf_Wm2": float(planet.qSurf_Wm2)}
            trial.update(score_targets(target, actual, tolerances))
            trial["ice_thickness_km"] = float(planet.zb_km)
            trial["ocean_thickness_km"] = float(planet.D_km)
        else:
            trial["reason"] = str(planet.invalidReason)
        return trial

    if qualification:
        report = qualify_single_epoch(tb, salt, ages[0], evaluate, tolerances,
            max_evaluations=max_evaluations, seed=seed, prior_variance=qualification_prior_variance,
            propose=engine.propose_feasible_catalogue)
        report.update({"template": file_provenance(template), "grid": file_provenance(grid_file),
                       "epoch_inputs": [file_provenance(p) for p in epoch_files],
                       "runtime": python_provenance(), "engine_identity": engine_identity,
                       "absolute_tolerances": tolerances})
        write_json(output, report)
        return report

    trials, reason = search_grid(tb, salt, ages, evaluate, max_evaluations=max_evaluations, seed=seed)
    total = len(tb) * len(salt) * len(epochs)
    result = {"template": file_provenance(template), "grid": file_provenance(grid_file),
              "epoch_inputs": [file_provenance(p) for p in epoch_files],
              "runtime": python_provenance(), "planned_evaluations": min(total, max_evaluations) if max_evaluations is not None else total,
              "full_grid_evaluations": total, "actual_evaluations": len(trials),
              "termination_reason": reason, "seed": seed,
              "absolute_tolerances": tolerances, "trials": trials}
    result["best"] = select_shared_salinity(trials, ages)
    result["limitations"] = ["Discrete supplied grid, not a continuous optimum or a time-dependent simulation.",
                             "Only salinity is constrained to be shared; other template inputs stay fixed.",
                             "Native invalid candidates are reported; unexpected solver exceptions propagate.",
                             "Tolerance satisfaction does not establish scientific validity."]
    write_json(output, result)
    return result
