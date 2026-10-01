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
