# IrrimPhysics

Scientific simulation and parameter inference for physical worlds.

## Architecture

IrrimPhysics deliberately separates two concerns:

1. **Physics** — given physical initial conditions and model choices, evolve the system and return physical state/history. Physics code has no knowledge of stories, canon, or desired outcomes.
2. **Fitting** — given external requirements, vary physical parameters and call the physics layer as a black box to find physically valid parameter sets whose simulated histories satisfy those requirements.

```text
physical parameters -> physics simulator -> physical history

requirements -> optimizer/search -> simulator evaluations -> feasible parameter sets
```

The simulator is intended to orchestrate established scientific engines where possible (for example VPLanet, MESA, REBOUND/REBOUNDx, and climate/interior models) rather than duplicate mature physics.

## Principles

- Scientific realism is a hard constraint.
- Derived quantities are computed, not manually canonized.
- Story requirements never enter physical equations.
- Model assumptions, engine versions, and provenance must be explicit.
- Uncertainty and parameter ranges are first-class.
- A solution is a reproducible parameter set + engine configuration + output history.

## Status

Initial scaffold. The first target problem is a long-timescale planetary-system evolution pipeline suitable for Aethel, but the physics layer is world-agnostic.
