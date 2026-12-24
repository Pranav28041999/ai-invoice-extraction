# Step 1: set up Python, create the sample invoices and run the evaluation.
# Python 3.12 and Ollama must already be installed (they are if you ran the
# ai-support-ticket-triage project; otherwise see SETUP.md).
# Everything is logged to run_log.txt in this folder.

$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
Start-Transcript -Path (Join-Path $PSScriptRoot "run_log.txt") -Append | Out-Null

function Step($text) { Write-Host "`n=== $text ===" -ForegroundColor Cyan }
function Fail($text) {
    Write-Host "`nPROBLEM: $text" -ForegroundColor Red
    Write-Host "Tell Claude about this; the details are in run_log.txt."
    Stop-Transcript | Out-Null
    Read-Host "Press Enter to close"
    exit 1
}

$extra = @(
    "$env:LOCALAPPDATA\Programs\Ollama",
    "$env:LOCALAPPDATA\Programs\Python\Python312",
    "$env:LOCALAPPDATA\Programs\Python\Python312\Scripts",
    "$env:ProgramFiles\Python312"
)
$env:Path = ($extra -join ";") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")

Step "1/6 Checking Python"
$py = $null
foreach ($candidate in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "$env:ProgramFiles\Python312\python.exe")) {
    if (Test-Path $candidate) { $py = $candidate; break }
}
if (-not $py) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) { $py = (& py -3.12 -c "import sys; print(sys.executable)" 2>$null) }
}
if (-not $py) { Fail "Python 3.12 was not found. Install it first (see SETUP.md)." }
& $py --version

Step "2/6 Starting Ollama"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { Fail "Ollama was not found. Install it first (see SETUP.md)." }
function OllamaUp { try { Invoke-WebRequest "http://127.0.0.1:11434" -UseBasicParsing -TimeoutSec 3 | Out-Null; return $true } catch { return $false } }
if (-not (OllamaUp)) {
    Start-Process ollama -ArgumentList "serve" -WindowStyle Minimized
    for ($i = 0; $i -lt 15 -and -not (OllamaUp); $i++) { Start-Sleep -Seconds 2 }
}
if (-not (OllamaUp)) { Fail "Ollama did not start. Open the Ollama app from the Start menu, then run this file again." }
ollama pull llama3.2:3b
if ($LASTEXITCODE -ne 0) { Fail "Could not download the model llama3.2:3b." }

Step "3/6 Setting up the Python environment"
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $py -m venv .venv }
$vpy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $vpy)) { Fail "Could not create the Python environment." }
& $vpy -m pip install --upgrade pip --quiet
& $vpy -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "Installing Python packages failed." }

Step "4/6 Creating 210 sample invoices"
if (-not (Test-Path "data\ground_truth.csv")) { & $vpy generate_invoices.py }
if (-not (Test-Path "data\ground_truth.csv")) { Fail "Creating the sample invoices failed." }

Step "5/6 Quick test with one invoice"
& $vpy extract.py data\invoices\invoice_001.pdf
if ($LASTEXITCODE -ne 0) { Fail "The test invoice failed." }

Step "6/6 Evaluation (regex baseline, then the LLM on all 210 invoices: about 10-20 minutes)"
& $vpy evaluate.py --backend regex
& $vpy evaluate.py --resume
if ($LASTEXITCODE -ne 0) { Fail "The evaluation stopped. Run 1_run_project.bat again; it will continue where it stopped." }

Write-Host "`n============================================================" -ForegroundColor Green
Write-Host " ALL DONE. Results are in the results folder." -ForegroundColor Green
Write-Host " Tell Claude it has finished." -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Stop-Transcript | Out-Null
Read-Host "Press Enter to close"
