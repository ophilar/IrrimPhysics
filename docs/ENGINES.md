# Engines

## Update policy

IrrimPhysics uses the latest available upstream engine versions.

- VPLanet tracks upstream `main`.
- spiroid tracks upstream `main`.
- `scripts/bootstrap-engines.sh` updates submodules with `--remote` before installation.
- REBOUND/REBOUNDx are installed from current compatible Python releases.
- MESA is external; use the latest official release and record the version used for each run.

## Reproducibility

Runs record the exact engine versions/commits actually used. The repository does not deliberately pin them as the preferred versions.

## Boundary

Adapters translate IrrimPhysics physical parameters into engine inputs and normalize outputs into physical histories. Story requirements remain confined to the fitting layer.
