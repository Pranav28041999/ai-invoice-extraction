# Version 2: keep the first results as results_v1, create a fresh set of invoices
# (different random seed) and run the whole evaluation again with the improved extractor.
Set-Location $PSScriptRoot
if ((Test-Path "results") -and -not (Test-Path "results_v1")) { Rename-Item "results" "results_v1" }
if (Test-Path "results") { Remove-Item "results" -Recurse -Force }
if (Test-Path "data") { Remove-Item "data" -Recurse -Force }
& (Join-Path $PSScriptRoot "run_project.ps1")
