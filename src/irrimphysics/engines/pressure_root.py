"""Bounded hydrostatic pressure iteration for a finite chemical parcel."""
from math import isfinite, log, exp

from scipy.optimize import brentq


def solve_pressure(evaluate, bracket, *, pressure_rtol, max_evaluations):
    """Find P_native(P) = g M_gas(P)/A with independent final closure."""
    lo, hi = map(float, bracket)
    if (not all(isfinite(v) for v in (lo, hi, pressure_rtol))
            or not 0 < lo < hi or not 0 < pressure_rtol < 1
            or type(max_evaluations) is not int or max_evaluations < 3):
        raise ValueError("Invalid pressure bracket, tolerance or evaluation budget")
    cache = {}

    def residual(log_p):
        if log_p not in cache:
            if len(cache) >= max_evaluations:
                raise RuntimeError("Pressure evaluation budget exhausted")
            target = exp(log_p)
            result = evaluate(target)
            native = float(result["native_pressure_pa"])
            hydro = float(result["hydrostatic_pressure_pa"])
            if not all(isfinite(v) and v > 0 for v in (native, hydro)):
                raise ValueError("Invalid native or hydrostatic pressure")
            if abs(native/target-1) > pressure_rtol:
                raise ValueError("Native fixed pressure differs from trial target")
            cache[log_p] = (log(native)-log(hydro), result)
        return cache[log_p][0]

    a, b = log(lo), log(hi)
    fa, fb = residual(a), residual(b)
    if fa*fb > 0:
        raise ValueError("Hydrostatic pressure root is not bracketed")
    root = brentq(residual, a, b, xtol=max(1e-14, pressure_rtol/100),
                  rtol=1e-14, maxiter=max_evaluations)
    residual(root)
    result = cache[root][1]
    if abs(result["native_pressure_pa"]/result["hydrostatic_pressure_pa"]-1) > pressure_rtol:
        raise ValueError("Final hydrostatic pressure mismatch")
    return exp(root), result
