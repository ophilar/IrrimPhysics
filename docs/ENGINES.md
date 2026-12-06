# Engines

## Update policy

IrrimPhysics follows the latest available upstream engine code rather than selecting
a preferred frozen version.

Tracked submodules:

- VPLanet (`main`) — radiogenic and thermal interior evolution.
- spiroid (`main`) — currently used as the source of its MESA stellar track;
  its executable is optional while upstream main has build issues.
- ExoPlaSim (`master`) — 3-D climate.
- AGNI (`main`) + SOCRATES (`main`) — radiative-convective climate cross-check.
- ROWS (`main`) — rocky/ocean-world interior structure and mass-radius validation.

REBOUND/REBOUNDx are current compatible Python dependencies for orbital verification
when needed.

`git submodule update --init --remote --recursive` refreshes the tracked engines.
Every run records the exact engine commits used, so results remain attributable even
though the preferred policy is "latest".

## MESA

The current 1-Msun stellar history is the MESA-derived track distributed by spiroid.
IrrimPhysics consumes the track; it does not pretend its own analytic stellar model is
equivalent to MESA.

A future change to stellar progenitor mass requires a corresponding MESA track. The
optimizer must not vary stellar mass while silently reusing a 1-Msun track.

## Boundary

Adapters translate physical scenario inputs into engine inputs and normalize outputs.
No engine adapter reads `problems/` or any story requirement.

## Additional coupling and qualification

IrrimPhysics remains the orchestrator and physical scenario authority. Prefer the
existing native VPLanet modules before building replacement physics.

- **VPLanet EqTide:** extend only with explicit physical tidal parameters and a
  validated coupling to the MESA mass/radius history. Aethel has no moon candidate
  or dissipation parameters yet.
- **VPLanet AtmEsc:** requires a physically justified XUV history and escape
  assumptions; the bolometric MESA luminosity is not an XUV substitute.
- **AMUSE:** an opt-in Hermite orbit diagnostic reads the existing scenario and
  MESA stellar track, integrates a selected finite interval with midpoint mass
  updates, and reports deviations from the current adiabatic solution. It does
  not replace the long-timescale pipeline. REBOUND remains available for
  independent orbital checks. Install the AMUSE framework and Hermite community
  code in the existing WSL Python environment following
  https://amuse.readthedocs.io/en/main/install/installing.html.
  Run `python -m irrimphysics orbit-check --help`; supply an in-track start/end
  age, step count and initial true anomaly. Repeat at finer steps and different
  phases before drawing physical conclusions. The real-backend regression is
  `python -m pytest tests/test_amuse_orbit.py -rs`.
- **FINAM:** defer until an environmental model requires standardized exchange
  and a geological-time-compatible clock is established.
- **preCICE:** defer until a concrete tightly coupled numerical boundary problem
  justifies iterative solver coupling.

Sources: https://virtualplanetarylaboratory.github.io/vplanet/help.html ,
https://amuse.readthedocs.io/en/main/reference/available-codes.html ,
https://finam.pages.ufz.de/ , https://precice.org/ .
