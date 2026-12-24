@echo off
title Step 3 - Send test invoices to n8n
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
  echo Run 1_run_project.bat first.
  pause
  exit /b 1
)
echo Sending 3 invoices to the n8n workflow (one familiar layout, two new ones)...
echo.
".venv\Scripts\python.exe" send_invoice.py data\invoices\invoice_001.pdf data\invoices\invoice_151.pdf data\invoices\invoice_181.pdf > n8n_test_output.txt 2>&1
type n8n_test_output.txt
echo.
echo Saved to n8n_test_output.txt. Tell Claude it has finished.
pause
