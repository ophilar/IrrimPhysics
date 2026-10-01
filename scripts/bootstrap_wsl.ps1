$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw "WSL2 is required. Install Ubuntu under WSL first."
}

$WslRepo = (& wsl.exe wslpath -u "$Repo").Trim()
if (-not $WslRepo) {
    throw "Could not translate repository path into WSL."
}

& wsl.exe bash -lc "cd '$WslRepo' && bash scripts/bootstrap_wsl.sh"
if ($LASTEXITCODE -ne 0) {
    throw "WSL bootstrap failed with exit code $LASTEXITCODE"
}
