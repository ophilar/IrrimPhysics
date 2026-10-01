# Engines

## Pinned submodules

- VPLanet: pinned to official release v2.5.36.
- spiroid: pinned to commit 12f80af22aaa4adc0ad317f78d5cc313d60f42d1.

These are physical engines. They do not receive story requirements.

## Package dependencies

REBOUND/REBOUNDx are installed through the Python optional dependency group because they provide native Python interfaces.

## MESA

MESA is not vendored. Use an official released MESA installation and expose it through `MESA_DIR`.
IrrimPhysics should store the inlists, track conversion, checksums, and engine version required to reproduce a run.

## Boundary

Adapters translate IrrimPhysics physical parameter objects into engine inputs and normalize outputs into physical histories.

The fitting layer is the only layer allowed to evaluate narrative/world requirements.
