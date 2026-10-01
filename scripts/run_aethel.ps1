param(
    [ValidateSet("none", "exoplasim", "agni")]
    [string]$Climate = "exoplasim"
)

$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw "WSL2 is required for the local scientific stack. Install WSL/Ubuntu first."
}

$WslRepo = (& wsl.exe wslpath -u "$Repo").Trim()
if (-not $WslRepo) {
    throw "Could not translate repository path into WSL."
}

Write-Host "Running IrrimPhysics locally through WSL2..."
& wsl.exe bash -lc "cd '$WslRepo' && bash scripts/run_aethel.sh '$Climate'"
if ($LASTEXITCODE -ne 0) {
    throw "IrrimPhysics failed with exit code $LASTEXITCODE"
}
