# Adaptive and validated numerical precision

Status: proposed design, source-reconciled at e993c5a40c87104936fa76c463f2fbd307ec545a; not a production implementation.
Shared arithmetic-method proposal: [DustPhysics precision roadmap](https://github.com/ophilar/DustPhysics/blob/abb5ba9c33cf247227f784685c413fa64cdbe897/docs/numerical-precision.md).
This document owns IrrimPhysics-specific decisions only. General reusable knowledge belongs in the AIRA knowledge corpus; link existing particles or propose missing ones under its canonical workflow.

## Current state and target

IrrimPhysics is the independent forward simulation and feasibility authority for scientifically constrained worlds, including Aethel. Preserve the optimizer/forward-model boundary and upstream engine ownership.

| Scope | Current evidence | Proposed improvement |
|---|---|---|
| Elemental reservoirs | physics/reservoirs.py converts inventories/rates/ages to float; fsum and closure gates | Exact rational reference ledger for represented constant transfers; retain fractional state across epochs where justified; distinguish actual model uncertainty |
| Pressure closure | engines/pressure_root.py binary64 log residual and Brent bracket | Stable log-ratio evaluation, certified residual sign and final bracket only where native evaluation error is bounded; otherwise indeterminate |
| Orbital calculations | engines/amuse_orbit.py floating-point orbital state, AMUSE integration and derived energy/eccentricity | Arb reference for near-parabolic energy and sensitive derived quantities; compare integrator convergence; validated ODE integration only for bounded problems with proven truncation and input bounds |
| Moon stability and phase transitions | physical threshold screens and native material engines | Certified threshold comparisons; propagate upstream error and model uncertainty, distinguish mathematical equality from uncertain threshold crossings |
| Atmospheric escape, mass/energy balance | native and analytic models, numerical rate/ledger interfaces | Exact or ball evaluation of sensitive scalar expressions and cancellation-prone sums; preserve uncertain rates as uncertain |
| Parameter fitting | fit/requirements.py numerical violations on physical history | Three-way feasibility (satisfied, violated, indeterminate) when rigorous output intervals are available; refine only unresolved regions; interval global optimization is a candidate, not a claim of certified feasibility |
| Stellar, interior, atmosphere and climate solvers | upstream MESA, VPLanet, ROWS, ExoPlaSim and other declared engines | Native precision and independent convergence studies; no wholesale arbitrary-precision replacement or unsupported interval certificate |

## Execution and acceptance

Constructive real arithmetic (CRA) supplies approximations at requested error bounds. Use exact rational arithmetic for algebraic conservation, reviewed FLINT Arb/Acb for real/complex enclosures, and adaptive exact predicates for discrete decisions. Precision escalation is conditional on a defined error target and bounded work. Never create a competing general arithmetic engine or claim that arbitrary precision resolves uncertain inputs, model closure, chaotic evolution, or time-integration truncation.

Prioritize (1) cancellation/closure in elemental reservoirs, (2) stable pressure residual and bracketing, (3) orbital energy and Roche/Hill threshold reference tests, (4) uncertainty-aware optimizer feasibility. Compare native output to independent analytic or rational witnesses and record achieved error, precision, model/input uncertainty, runtime, RAM and unresolved cases. Measure escalation frequency before admitting the expensive path. Require a separate validated integration method for any claim of rigorous trajectory enclosure. The optimizer may certify an entire scenario region only when the underlying physical outputs and inequalities are valid over that region; a pointwise floating-point evaluation cannot do so.

Existing interfaces, native solver choices, scientific tolerances and canonical scenario inputs remain unchanged by this proposal. No dependency is installed. AIRA knowledge candidates are the same general arithmetic methods linked from DustPhysics, not new duplicate particles.

## Evidence

- FLINT ball arithmetic: https://flintlib.org/doc/guide/types/ball-arithmetic.html
- FLINT rigorous numerics and truncation bounds: https://flintlib.org/doc/examples_arb.html
- Rein & Spiegel, IAS15 (2015), DOI 10.1093/mnras/stu2164: https://doi.org/10.1093/MNRAS/STU2164 — adaptive timestep and long-term error study; not a rigorous interval trajectory solver.


## First implementation increment (2026-12-08)

The closed elemental ledger retains exact rational state of the represented
binary64 ages, masses and rates between epochs. Transfers, depletion and
closure use that state; report values remain binary64 and expose the
separate residual due to rounding the inventory for serialization. This
prevents repeated small transfers from disappearing from large inventories.
It does not establish the accuracy of externally supplied rates.
Pressure closure evaluates log1p of the relative difference near equilibrium
and uses explicit residual signs rather than their product. Native solver
calls and scientific tolerances are unchanged; these are stable numerical
evaluations, not certified bounds on the native equilibrium model.
Regression cases exercise sub-ULP transfers and adjacent pressures.
No new arithmetic dependency or upstream fork is required for this increment.


## Consolidation

The elemental ledger, closed native phase partition audit, and planetary
parcel projection share the exact represented inventory difference in
physics/reservoirs.py. Each caller retains its physical acceptance budget.
This prevents a rounded phase sum from hiding a residual smaller than the
ULP of a large stock. Keep the numerical decisions local to the physical
model rather than extracting a trivial Fraction wrapper into Fluxcommon.
Particle optical aggregation belongs to DustPhysics, consumed through the
existing reviewed vendor and artifact boundary.


Equilibrium redistribution and native elemental escape checks now share
the exact represented-inventory relative comparison while preserving the
existing symmetric relative tolerances. Moon Roche/Hill screen decisions
use exact algebraic comparisons; displayed radii and periods remain
floating-point quantities. These certify the specified algebraic screens,
not the physical validity of their approximations.


The AMUSE final-state diagnostic now rationalizes the two-body specific
energy difference. Its numerator is evaluated exactly on represented
relative coordinates, velocities and gravitational parameter. This
preserves the bound/unbound decision near parabolic energy even when
the kinetic norm would round away a small excess. Only the final scalar
diagnostic uses fractions; no changes are made to native trajectory
integration. Exact parabolic and sub-ULP kinetic-energy cases have
dedicated regression coverage.


## Certified orbital energy and shared precision ownership

The explicitly selected `specific_orbital_energy_enclosure` API uses
the same exact orbital invariants and rationalized denominator as the
existing binary64 diagnostic, with Arb evaluation of the square root.
The shared `fluxcommon_certified_arithmetic` package owns input conversion
and adaptive precision; no project-local duplicate controller is created.
The private Fluxcommon scientific integration workflow verifies the
reviewed IrrimPhysics revision on CPython 3.12 with the publisher-hashed ABI3 wheel profile. For local operation
install that package from the existing shared Fluxcommon checkout using
its documented build requirements and reviewed wheel lock. Base/native
solver profiles are unchanged. This is an enclosure of instantaneous
energy for represented relative inputs, not of the AMUSE trajectory.

```python
from irrimphysics.engines.amuse_orbit import specific_orbital_energy_enclosure
bits, energy = specific_orbital_energy_enclosure(
    (1., 0., 0.), (1., 1., 2.**-30), 1.,
    initial_bits=32, target_bits=80, max_bits=256)
```

The workflow independently compares the rationalized result with direct
high-precision energy subtraction and verifies the near-parabolic cases.
The numerical budget is explicitly selected by the caller.


### Internal integration boundary

Fluxcommon is a private repository. The public consumer's default
GitHub Actions token cannot read it. Certified arithmetic is an
explicit internal profile, verified by the owner-side Fluxcommon
scientific integration workflow. That workflow reads pinned public
consumer commits; no private repository credentials are exposed to
public CI. The ordinary public numerical and security checks remain
unchanged. The operator may run the certified integration tests from
an authorized existing Fluxcommon checkout.


## Actual orbital scalar API profile

Run `python integration/arb/profile_orbital_energy.py` in the existing
authorized certified environment. Profile 128 represented states with
exact parabolic, sub-ULP excess, near-bound and ordinary irrational-radius
cases across powers-of-two scales. Check every result against independent
256-bit direct Arb evaluation. Require exact sign and relative magnitude
agreement within 1e-14 for binary64, or the existing 80-bit relative
accuracy gate and reference overlap for certified results. The binary64
control has a different accuracy budget and must not be compared as an
80-bit candidate. Use seven unprofiled timings and separate cProfile
traces for explicit initial precision 32/64/128/256. This is a scalar
diagnostic experiment, not a convergence result for the native AMUSE
trajectory. No production precision policy is changed.


### Orbital profile and exact norm optimization

Private integration run 48050045739 qualified all 128 states. Median
microseconds/state: binary64 with exact sign 20.977; certified at initial
32/64/128/256 bits 34.995/29.986/26.578/26.718. Fractions in the exact
invariants dominate the profile. Binary64 outputs use a different error
budget from certified values.

A local standard-library experiment compared the original sum of squared
Fractions with a single Fraction constructed from exact integer ratios.
All 1004 vectors matched exactly, including subnormal and very large
components. On the same local process, the minimum of five timings of
20 batches of 1004 widely scaled vectors was 0.316 s versus 0.249 s;
on 900 ordinary/near-parabolic vectors it was 0.117 s versus 0.036 s.
These are isolated component timings, not whole API speedups.
For binary64 inputs all denominators are powers of two; using their
largest as common denominator is exact. Reuse this single norm calculation
in both orbital paths and retain Fraction for the normalized result.
Regression tests exercise exact equality with the previous formulation.
Native AMUSE and whole API timing qualification remain separate.


### Controlled before/after comparison

Run 48054784385 passed nine IrrimPhysics tests (one native AMUSE skip)
and the 128-state profile. Binary64 exact-sign median was 18.504 us;
certified 32/64/128/256-bit starts were 43.563/36.416/30.841/30.645 us.
The older run used different hosted hardware, so the apparent certified
slowdown or binary64 improvement is not an attributable effect.

Use the prior reviewed Git object 179e17d4c7e08850968db0eba4db5e5fae563da0
as the baseline, extracted temporarily rather than preserving another
production implementation. Compare both on one process and runner with
alternating execution order, identical 128-state reference, explicit
accuracy gates, and seven repetitions. Independent local rerun of
the exact squared norm reference matched all 1904 vectors; minimum of
five timings over 20 batches: wide scales 0.3003 -> 0.2310 s, ordinary
scales 0.1088 -> 0.0333 s. These are component timings only.


### Verified orbital speedup and native convergence gate

The paired same-process comparison (Fluxcommon run 48055323546) passed
all 128 states for both revisions and nine regression tests. Median
microseconds/state, baseline -> optimized: binary64 17.127 -> 9.927;
certified initial 32/64/128/256 bits 29.431 -> 22.821, 25.608 -> 18.738,
22.371 -> 15.498, 22.558 -> 15.583. The exact norm optimization is
retained; no further arithmetic engine is justified by this profile.

Add a synthetic 30-year linear mass loss (1 to 0.9 solar masses) test
against continuous, dimensionless two-body integration. Local reference
trial with the existing Aethel parameters: DOP853 at rtol 1e-13 and
RK45 at rtol 1e-12 agreed within 3.1e-11 AU and 1.1e-12 eccentricity.
An independent piecewise-midpoint reference trial at 8/16/32/64 mass
updates gave max normalized element errors 1.583e-3, 3.786e-4,
9.366e-5, 2.335e-5. This is evidence for the discretization test
design, not native AMUSE results. Require actual native refinement
to reduce error and meet the existing 1e-3 diagnostic-scale tolerance.
Ordinary CI verifies the reference; the native test requires Hermite.

Native qualification dependency candidate: AMUSE v2026.3.0,
abf2cc4fbf3d6ad926f1f41687ebd945e6f4e4cd. The upstream release
contains the Hermite community interface and recommends its setup
installer. Resolve and audit the exact dependency/build closure before
installing in an authorized Linux environment. No unreviewed install,
new mandatory dependency or native convergence claim.


### AMUSE dependency admission

Private integration 48056417171 verified the independent continuous
reference (10 tests passed, two native tests skipped). The pinned AMUSE
framework declares docutils, mpi4py, NumPy and h5py; Hermite additionally
requires the framework, C++ and MPI. Resolve the build/runtime wheel
closure directly from the pinned upstream pyproject metadata, preserving
the reviewed base lock. The candidate workflow performs dry-run wheel
resolution and vulnerability audit without installing the candidate or
executing upstream source. Review its exact lock and native build inputs
before attempting the native tests. No automatic installation into the
production profile or GPU claim is implied.


### Native AMUSE dependency qualification

Locked integration run 48056417171 passed ten IrrimPhysics tests,
including the independent continuous mass-loss reference; the two
native Hermite tests were skipped. Upstream v2026.3.0 framework and
Hermite package metadata require docutils, mpi4py, NumPy, h5py and
hatchling/versioningit at build time. The pinned upstream Hermite
Makefile generates a C++ MPI worker using amusifier and links AMUSE's
stopping-condition and MPI libraries. The upstream framework installer
builds the native libraries before installing the Python package.

The existing wheel resolver now has an AMUSE candidate profile; the
qualification workflow resolves against the existing project pins on
CPython 3.12, audits the candidate closure and exports its exact hashes.
The candidate is not yet an admitted runtime lock. Review compatibility
and advisories, then build only framework and Hermite from the pinned
source with reviewed build tools and MPI libraries; run the upstream
worker checks and the two native regression tests without skips.
Do not add AMUSE to the mandatory Python environment or replace the
native upstream solver. GPU validation remains a separate device task.
