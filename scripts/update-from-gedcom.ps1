# Usage: .\scripts\update-from-gedcom.ps1 [-Gedcom path\to\file.ged]
# Copies a new GEDCOM into Vault\raw (if given), then rebuilds the data, geocodes any new places
# (slowly, cached), regenerates the vault notes and military checklist, and redeploys the site.
param([string]$Gedcom)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if ($Gedcom) {
    Copy-Item $Gedcom (Join-Path $root "Vault\raw") -Force
}

python genealogy-site\build-data.py
if ($LASTEXITCODE) { throw "build-data failed" }
python scripts\geocode-places.py
if ($LASTEXITCODE) { throw "geocode-places failed" }
python scripts\generate-people-notes.py
if ($LASTEXITCODE) { throw "generate-people-notes failed" }
python scripts\generate-military-checklist.py
if ($LASTEXITCODE) { throw "generate-military-checklist failed" }
& "$PSScriptRoot\deploy-local.ps1"
