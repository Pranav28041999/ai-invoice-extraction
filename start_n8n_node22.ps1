# Runs n8n with a private, portable copy of Node.js 22 (n8n does not support Node.js 26).
# Nothing is installed system-wide: Node 22 is unpacked into the "tools" folder here.

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$log = Join-Path $PSScriptRoot "n8n_log.txt"
function Log($text) { Write-Host $text; Add-Content -Path $log -Value $text -Encoding UTF8 }
Set-Content -Path $log -Value "n8n start (Node 22) $(Get-Date)" -Encoding UTF8

# Reuse the Node.js 22 and n8n download from the ticket-triage project if it is next to this folder.
$sibling = Join-Path (Split-Path $PSScriptRoot -Parent) "ai-support-ticket-triage\tools"
$tools = if (Test-Path $sibling) { $sibling } else { Join-Path $PSScriptRoot "tools" }
$nodeDir = Get-ChildItem $tools -Directory -Filter "node-v22*" -ErrorAction SilentlyContinue | Select-Object -First 1

if (-not $nodeDir) {
    Log "Downloading a portable Node.js 22 (about 30 MB)..."
    New-Item -ItemType Directory -Force -Path $tools | Out-Null
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $index = Invoke-RestMethod "https://nodejs.org/dist/index.json"
    $v22 = $index | Where-Object { $_.version -like "v22.*" -and $_.files -contains "win-x64-zip" } | Select-Object -First 1
    if (-not $v22) { Log "Could not find Node.js 22 on nodejs.org."; Read-Host "Press Enter to close"; exit 1 }
    $name = "node-$($v22.version)-win-x64"
    $zip = Join-Path $tools "$name.zip"
    Invoke-WebRequest "https://nodejs.org/dist/$($v22.version)/$name.zip" -OutFile $zip -UseBasicParsing
    Log "Unpacking..."
    Expand-Archive $zip -DestinationPath $tools -Force
    Remove-Item $zip
    $nodeDir = Get-Item (Join-Path $tools $name)
}

$env:Path = "$($nodeDir.FullName);" + $env:Path
$env:npm_config_cache = Join-Path $tools "npm-cache"   # separate cache, so nothing built for Node 26 is reused
$env:npm_config_loglevel = "error"                     # hide the hundreds of harmless warnings

Log ("Using node " + (& node --version))
Log "Installing and starting n8n. The first time this takes 10-20 minutes."
Log "When you see 'Editor is now accessible via: http://localhost:5678', open that address in your browser."
Log "KEEP THIS WINDOW OPEN while you use n8n."

$ErrorActionPreference = "Continue"
& npx.cmd -y n8n 2>&1 | ForEach-Object { $line = $_.ToString(); Write-Host $line; Add-Content -Path $log -Value $line -Encoding UTF8 }

Log "n8n has stopped."
Read-Host "Press Enter to close"
