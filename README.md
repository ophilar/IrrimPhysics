# IrrimPhysics

Scientific forward simulation and parameter inference for physical worlds.

## Separation of concerns

```text
physical scenario -> physical engines -> physical histories

story requirements -> optimizer -> repeated physical simulations -> feasible parameter sets
```

The forward simulator never reads story requirements. Aethel is one scenario; the
physics layer is world-agnostic.

## Aethel physical SSOT

`scenarios/aethel/physical.yaml` is the single source of physical candidate inputs
and model assumptions.

`problems/aethel.yaml` is separate and contains story-facing fitting requirements.

Generated engine inputs and all derived quantities live under `outputs/` and are
not authoritative inputs.

## Current physical pipeline

1. MESA stellar track from the recorded spiroid source.
2. Adiabatic orbital response to isotropic stellar mass loss.
3. VPLanet `RadHeat + ThermInt` interior evolution.
4. Conductive buried-ocean/ice screening coupled to stellar and geothermal history.
5. ROWS interior-structure validation when an iron composition is supplied.
6. Automatic selection of all rising/falling stellar-flux crossing epochs.
7. ExoPlaSim 3-D climate at distinct rising/falling flux-crossing epochs;
   nearby duplicate crossings are suppressed by a physical time tolerance.
   AGNI+SOCRATES is an optional radiative-convective cross-check. ExoPlaSim's
   explicit radiative absorbers are CO2 and H2O; its Rayleigh treatment assumes
   a broadly Earth-like bulk gas mixture.
8. Optional aerosol optics from the recorded DustPhysics submodule, coupled to
   AGNI/SOCRATES and ExoPlaSim. See [aerosol coupling](docs/aerosol-coupling.md).
9. Provenance captures the exact commits actually used.

Cheap analytic screens exist for gravity, escape velocity, water pressure,
high-pressure ice risk, Jeans escape, and moon orbital stability. They are explicitly
labelled screens rather than replacements for higher-fidelity engines.

## Local Windows 11 execution

Simulation development is local, not GitHub Actions. Simulation workflows are manual regression/debug tools; security checks run automatically.

Use WSL2/Ubuntu on Linux x86_64 with Python 3.12 for the reviewed scientific stack.

One-time system dependencies:

```powershell
.\scripts\bootstrap_wsl.ps1
```

Then from PowerShell:

```powershell
.\scripts\run_aethel.ps1 -Climate exoplasim
```

Other modes:

```powershell
.\scripts\run_aethel.ps1 -Climate none
.\scripts\run_aethel.ps1 -Climate agni
```

The runner checks out the committed submodule revisions, creates an
isolated `.venv`, installs reviewed SHA-256-locked dependencies, runs tests and preflight checks,
then executes the forward pipeline and plots. AGNI mode additionally requires a
Julia 1.13.4 installation and reviewed AGNI data and manifest locks. See [security review](docs/security-review.md) for the qualification boundary.

## Useful commands

```bash
python -m irrimphysics validate --environment
python -m irrimphysics forward
python -m irrimphysics plot
python -m irrimphysics rows-fit-radius
python -m irrimphysics fit-screening
python -m irrimphysics climate --engine exoplasim
python -m irrimphysics agni-configs
python -m irrimphysics plot-aerosol --input <report.json> --output <plot.png>
python -m irrimphysics plot-climate-map --input <native.npz> --variable ts --time-index 0 --output <map.png>
```

## Still input-limited, not implementation-limited

Some high-fidelity calculations intentionally remain disabled until physical inputs
exist:

- multi-Gyr moon tidal evolution: no moon mass/radius/dissipation candidate selected;
- hydrodynamic atmospheric escape: the MESA track does not provide a defensible XUV
  history for the complete post-main-sequence evolution;
- formation/devolatilization history: no formation model/candidate has yet been
  selected.

The code reports these gaps instead of inventing parameters.

## Principles

- Scientific realism is a hard constraint.
- Story requirements never enter physical equations.
- Derived quantities are computed, not manually canonized.
- Prefer validated external scientific engines over bespoke physics.
- Upstream engine revisions are reviewed and committed explicitly; individual runs record exact commits.
- Uncertainty and parameter ranges are first-class.

## Cinematic reference rendering

DustPhysics owns the shared native Mitsuba/Eradiate reference renderer; IrrimPhysics supplies the physical scene. See [rendering workflow](docs/aerosol-coupling.md#reference-rendering). Scientific plots remain diagnostic tools.

## Experimental optimization comparison

The production solver remains SciPy differential evolution. An optional, explicit
benchmark compares its grid-constrained variant with the shared Bayesian optimizer
on the same physical screening evaluator, identical starting coordinate and maximum
number of distinct evaluations. No changes to the physical scenario or production
fit are made. Initialize the pinned `vendor/fluxcommon` submodule, build and install
its reviewed Python optimization wheel using its own packaging instructions (Node.js
is required), then run from the repository root:

```sh
python scripts/benchmark_optimization.py --problem problems/aethel.yaml --levels 5 --budget 20 --seeds 0 1 2 3 4
```

The JSON report includes per-seed objective traces, actual evaluation counts,
requests, wall time, feasibility and input fingerprints. A solver can stop before
using its allowance; compare at matched evaluation counts using the traces rather
than claiming equal usage from equal caps. The current screening problem is cheap
and underconstrained; results are not sufficient to replace native scientific
optimization. Qualify on held-out expensive physical problems before adoption.

Initial isolated gravity-screening evidence is recorded in [optimizer qualification](docs/optimizer-qualification.md). The full reviewed-runtime benchmark and expensive physical model qualification remain separate.
