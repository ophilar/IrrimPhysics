# Architecture

## Authority boundary

IrrimPhysics has two deliberately separate layers:

```text
physical scenario -> forward simulator -> physical history
story requirements -> optimizer -> repeated forward simulations -> feasible scenarios
```

The forward simulator never imports or reads `problems/`.

## Physical SSOT

`scenarios/<world>/physical.yaml` contains physical initial conditions and explicit
model assumptions. Generated engine-specific files are disposable outputs.

For Aethel:
- physical candidate: `scenarios/aethel/physical.yaml`
- story-facing fitting problem: `problems/aethel.yaml`

## Forward layers

1. **Stellar/orbital** — a MESA-derived stellar track; adiabatic orbital response to
   isotropic stellar mass loss.
2. **Planet structure** — analytic preflight plus ROWS mass/radius/water/iron
   validation.
3. **Interior thermal history** — VPLanet RadHeat + ThermInt.
4. **Ocean/ice coupling** — coupled stellar + geothermal history with an explicitly
   low-order conductive buried-ocean screen; ROWS provides independent phase/profile
   validation.
5. **Atmosphere** — thermal Jeans escape is a preflight only. Hydrodynamic/XUV escape
   is disabled until a defensible XUV history is provided.
6. **Climate** — physical flux-crossing epochs are sampled with ExoPlaSim; AGNI +
   SOCRATES is an optional independent radiative-convective cross-check.
7. **Moon** — Roche/Hill/orbital stability is available. Secular tidal evolution is
   disabled until a physical moon candidate and dissipation parameters exist.

Each run records exact upstream commits; engine revisions are updated explicitly through reviewed Git submodule changes.

## Fidelity rule

A low-order screen may reject obviously inconsistent parameters, but it cannot
establish a scientific result where a higher-fidelity backend exists. Results carry
limitations explicitly.

## Optimization

The optimizer owns requirements and parameter search. It treats forward physics as a
black box. Cheap screening evaluation exists for early search; expensive
VPLanet/ROWS/climate evaluations can be promoted later without changing the simulator
boundary.

## Execution

Development simulations run locally on Windows 11 through WSL2/Codex.

```powershell
.\scripts\bootstrap_wsl.ps1
.\scripts\run_aethel.ps1 -Climate exoplasim
```

Simulation workflows have no push trigger and are not the interactive simulation environment. Security checks run on changes and on a schedule.

## Numerical precision roadmap

See [adaptive and validated numerical precision](numerical-precision.md) for the proposed precision strategy and admission criteria.
