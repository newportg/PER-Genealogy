param(
    [string]$WebServerRoot = 'C:\Source\Repos\WebServer',
    [string]$SiteName = 'PER-Genealogy',
    [string]$SiteUrl = 'http://localhost:8080/PER-Genealogy/'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$site = Join-Path $root 'genealogy-site'
$ged = Join-Path $root 'Vault\raw\Gary Newport Family Tree.ged'
$sites = Join-Path $WebServerRoot 'sites'
$destination = Join-Path $sites $SiteName

if (-not (Test-Path -LiteralPath $sites -PathType Container)) {
    throw "Webserver sites directory not found at $sites."
}

& python (Join-Path $site 'build-data.py') $ged
if ($LASTEXITCODE -ne 0) {
    throw "Data build failed with exit code $LASTEXITCODE."
}

& robocopy $site $destination /MIR /XJ /XF build-data.py project.json /R:2 /W:1 /NFL /NDL /NJH /NJS
if ($LASTEXITCODE -ge 8) {
    throw "Site copy failed with robocopy exit code $LASTEXITCODE."
}

$stamp = Get-Date -Format 'yyyyMMddHHmmss'
$destIndex = Join-Path $destination 'index.html'
$html = [System.IO.File]::ReadAllText($destIndex) -replace '\?v=\w+"', "?v=$stamp`""
[System.IO.File]::WriteAllText($destIndex, $html, (New-Object System.Text.UTF8Encoding $false))

@{ title = 'Family Explorer'; description = 'Newport family tree: people, dates and links to parents, spouses, siblings and children.' } |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $destination 'project.json') -Encoding UTF8

foreach ($file in 'index.html', 'app.js', 'data.js', 'places.js', 'styles.css', 'family.css') {
    $url = $SiteUrl.TrimEnd('/') + '/' + $file
    try {
        $served = Invoke-WebRequest -Uri $url -UseBasicParsing -Headers @{ 'Cache-Control' = 'no-cache' } -TimeoutSec 10
    }
    catch {
        throw "Site copied to $destination, but $url could not be reached: $($_.Exception.Message)"
    }
    $expected = (Get-Item -LiteralPath (Join-Path $destination $file)).Length
    if ($served.StatusCode -ne 200 -or $served.RawContentLength -ne $expected) {
        throw "$url did not return the deployed $file."
    }
}

Write-Host "Deployed and verified: $SiteUrl"
