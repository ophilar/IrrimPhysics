"""Bounded profile of actual orbital energy APIs and independent Arb reference.

Run from the reviewed consumer environment with the shared precision package.
The exact sign and magnitude gate are independent of timings.
"""
import argparse
import cProfile
import importlib.util
from collections import Counter
import json
from math import nextafter, inf
import pstats
from statistics import median
from time import perf_counter

from flint import ctx
from fluxcommon_certified_arithmetic import ball
from irrimphysics.engines import amuse_orbit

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


def load_baseline(path):
    spec=importlib.util.spec_from_file_location("orbital_baseline",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline",help="Exact historical source extracted from a reviewed Git object")
    args=parser.parse_args()
    candidates={"current":amuse_orbit}
    if args.baseline:
        candidates["baseline"]=load_baseline(args.baseline)
    states=list(cases())
    refs=references(states)
    report={"cases":len(states),"relative_target_bits":TARGET,"repeats":REPEATS,"trials":[]}
    for start in (None,32,64,128,256):
        def run(module):
            if start is None:
                return [module.specific_orbital_energy(*state) for state in states]
            return [module.specific_orbital_energy_enclosure(*state,initial_bits=start,target_bits=TARGET,max_bits=MAX_BITS)
                    for state in states]
        timings={name:[] for name in candidates}
        results={}
        for name,module in candidates.items():
            validate(run(module),refs,start is not None)
        # Alternate ordering to reduce systematic temperature/warmup bias.
        for i in range(REPEATS):
            order=list(candidates)
            if i%2:
                order.reverse()
            for name in order:
                t=perf_counter()
                result=run(candidates[name])
                timings[name].append(perf_counter()-t)
                validate(result,refs,start is not None)
                results[name]=result
        for name,module in candidates.items():
            profiler=cProfile.Profile()
            profiler.runcall(run,module)
            stats=pstats.Stats(profiler)
            hot=[{"function":f"{file}:{line}:{func}","calls":nc,"self_seconds":tt,"cumulative_seconds":ct}
                 for (file,line,func),(_,nc,tt,ct,_) in
                 sorted(stats.stats.items(),key=lambda row:row[1][2],reverse=True)[:12]]
            result=results[name]
            report["trials"].append({"candidate":name,"initial_bits":start,
                                     "median_seconds_per_call":median(timings[name])/len(states),
                                     "final_precision_counts":dict(Counter(r[0] for r in result)) if start is not None else None,
                                     "profile_top_self_time":hot})
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
