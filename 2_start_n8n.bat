@echo off
title Step 2 - n8n (keep this window open)
echo ============================================================
echo  STEP 2: Starting n8n with a private copy of Node.js 22
echo  The first start can take 10-20 minutes. Quiet periods are normal.
echo  (If n8n is already open from the triage project, just close this window.)
echo  Wait for: "Editor is now accessible via: http://localhost:5678"
echo  KEEP THIS WINDOW OPEN while you use n8n.
echo ============================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_n8n_node22.ps1"
