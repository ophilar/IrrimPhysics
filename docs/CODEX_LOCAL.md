# Local Codex execution

Run from the IrrimPhysics repository on Windows 11.

## One-time setup

```powershell
.\scripts\bootstrap_wsl.ps1
```

AGNI mode additionally requires a current Julia installation inside WSL.

## Main run

```powershell
.\scripts\run_aethel.ps1 -Climate exoplasim
```

This intentionally runs on the local PC, not GitHub Actions. It:

1. refreshes tracked scientific engines to latest upstream;
2. creates/uses an isolated WSL `.venv`;
3. installs IrrimPhysics and VPLanet;
4. runs the test suite and physical/environment preflight;
5. derives a ROWS iron-fraction radius-fit diagnostic without modifying the SSOT;
6. runs MESA-track stellar/orbital evolution and VPLanet interior evolution;
7. couples geothermal + stellar histories and writes ocean/ice screening intervals;
8. writes plots and physical flux-crossing epochs;
9. runs ExoPlaSim climate samples and transition brackets.

Outputs live under `outputs/aethel/`.

## Alternate modes

```powershell
.\scripts\run_aethel.ps1 -Climate none
.\scripts\run_aethel.ps1 -Climate agni
```

Do not automatically copy derived values back into
`scenarios/aethel/physical.yaml`. Derived candidates must be reviewed first.
