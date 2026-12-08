"""Bounded profile of actual orbital energy APIs and independent Arb reference.

Run from the reviewed consumer environment with the shared precision package.
The exact sign and magnitude gate are independent of timings.
"""
import cProfile
from collections import Counter
import json
from math import nextafter, inf
import pstats
from statistics import median
from time import perf_counter

from flint import ctx
from fluxcommon_certified_arithmetic import ball
from irrimphysics.engines.amuse_orbit import specific_orbital_energy, specific_orbital_energy_enclosure

TARGET=80
MAX_BITS=256
REPEATS=7


def cases():
    # Include exact parabolic, near-parabolic and ordinary physical scales.
    for i in range(32):
        scale=2.**(i-16)
        yield ((scale,0.,0.),(1.,1.,0.),scale)
        yield ((scale,0.,0.),(1.,1.,2.**-30),scale)
        yield ((scale,0.,0.),(1.,nextafter(1.,0.),0.),scale)
        yield ((3.*scale,4.*scale,5.*scale),(2.,3.,4.),50.*scale)


def references(states):
    with ctx.workprec(MAX_BITS):
        return [sum(ball(x)**2 for x in v)/2-ball(mu)/sum(ball(x)**2 for x in p).sqrt()
                for p,v,mu in states]


def validate(results,refs,certified):
    with ctx.workprec(MAX_BITS):
        for result,ref in zip(results,refs,strict=True):
            if certified:
                _,value=result
                if not value.is_finite() or not (value.is_zero() or value.rel_accuracy_bits()>=TARGET):
                    raise ArithmeticError("Accuracy requirement not met")
                if not value.overlaps(ref):
                    raise ArithmeticError("Independent reference mismatch")
            else:
                value=ball(result)
                # Require the exact sign and relative agreement for nonzero cases.
                if ref.is_zero():
                    if not value.is_zero():
                        raise ArithmeticError("Exact parabolic energy mismatch")
                elif not ((ref>0 and value>0) or (ref<0 and value<0)):
                    raise ArithmeticError("Sign mismatch")
                elif not abs(value-ref)<=abs(ref)*ball("1e-14"):
                    raise ArithmeticError("Binary64 magnitude mismatch")


def main():
    states=list(cases())
    refs=references(states)
    report={"cases":len(states),"relative_target_bits":TARGET,"repeats":REPEATS,"trials":[]}
    for start in (None,32,64,128,256):
        if start is None:
            def run():
                return [specific_orbital_energy(*state) for state in states]
        else:
            def run():
                return [specific_orbital_energy_enclosure(*state,initial_bits=start,target_bits=TARGET,max_bits=MAX_BITS)
                        for state in states]
        timings=[]
        for _ in range(REPEATS):
            t=perf_counter()
            result=run()
            timings.append(perf_counter()-t)
            validate(result,refs,start is not None)
        profiler=cProfile.Profile()
        profiler.runcall(run)
        stats=pstats.Stats(profiler)
        hot=[{"function":f"{file}:{line}:{func}","calls":nc,"self_seconds":tt,"cumulative_seconds":ct}
             for (file,line,func),(_,nc,tt,ct,_) in
             sorted(stats.stats.items(),key=lambda row:row[1][2],reverse=True)[:12]]
        report["trials"].append({"initial_bits":start,"median_seconds_per_call":median(timings)/len(states),
                                 "final_precision_counts":dict(Counter(r[0] for r in result)) if start is not None else None,
                                 "profile_top_self_time":hot})
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
