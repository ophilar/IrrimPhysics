"""Bounded hydrostatic pressure iteration for a finite chemical parcel."""
from math import isfinite, log, log1p, exp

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
            if abs(native-target)/target > pressure_rtol:
                raise ValueError("Native fixed pressure differs from trial target")
            # Within a factor of two the binary64 subtraction is exact
            # (Sterbenz's lemma); log1p preserves near-closure residuals.
            # Far from closure use separate logs to avoid ratio overflow.
            delta=(native-hydro)/hydro
            value=log1p(delta) if -.5<=delta<=1 else log(native)-log(hydro)
            cache[log_p] = (value, result)
        return cache[log_p][0]

    a, b = log(lo), log(hi)
    fa, fb = residual(a), residual(b)
    if (fa>0 and fb>0) or (fa<0 and fb<0):
        raise ValueError("Hydrostatic pressure root is not bracketed")
    root = brentq(residual, a, b, xtol=max(1e-14, pressure_rtol/100),
                  rtol=1e-14, maxiter=max_evaluations)
    residual(root)
    result = cache[root][1]
    native=float(result["native_pressure_pa"])
    hydro=float(result["hydrostatic_pressure_pa"])
    if abs(native-hydro)/hydro > pressure_rtol:
        raise ValueError("Final hydrostatic pressure mismatch")
    return exp(root), result
