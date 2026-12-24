# Setup and run guide (Windows)

This project uses the same tools as the [support ticket triage](https://github.com/Pranav28041999/ai-support-ticket-triage) project: **Python 3.12, Ollama with `llama3.2:3b`, and n8n on Node.js 22**. If that project already runs on your computer, nothing new needs installing. Otherwise run its `1_install_tools.bat` first, or install Python 3.12 and Ollama yourself.

## Double-click the numbered files, in order

| File | What it does | Your part |
| --- | --- | --- |
| `1_run_project.bat` | Sets up Python, creates 210 sample invoices, tests one, then runs the regex baseline and the LLM evaluation (about 10–20 minutes) | Leave it running. If it stops, run it again and it continues where it left off. Everything is logged to `run_log.txt`. |
| `2_start_n8n.bat` | Starts n8n. If the triage project sits next to this folder, it reuses that project's Node.js 22 and n8n download, so it starts much faster. | Keep the window open. Skip this if n8n is already running. |
| `3_send_test_invoices.bat` | Sends 3 invoices to the workflow (one familiar layout, two new ones) and saves the answers to `n8n_test_output.txt` | Nothing; run it after the workflow is active |
| `4_rerun_version2.bat` | Optional: keeps the first results as `results_v1`, creates a fresh set of invoices and runs the whole evaluation again (about 10 minutes) | Nothing |

If Windows shows **"Windows protected your PC"**, click **More info**, then **Run anyway**.

## n8n steps

1. Open **http://localhost:5678** and sign in with your n8n owner account.
2. Click **Create workflow**, open the **⋯** menu at the top right, choose **Import from File**, and select `n8n_workflow.json`.
3. Click **Save**, then switch the workflow to **Active** (or **Publish** in newer versions).
4. Double-click `3_send_test_invoices.bat`.
5. Open **Executions** in the left menu and click the latest run. Take two screenshots: the workflow canvas, and one successful execution.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| "Python 3.12 was not found" / "Ollama was not found" | Install them (see the top of this page), restart the computer, and run `1_run_project.bat` again. |
| The node "Extract fields with LLM" says the connection was refused | Make sure Ollama is running (llama icon in the taskbar). The workflow uses `127.0.0.1`, not `localhost`, on purpose. |
| `3_send_test_invoices.bat` shows 404 | The workflow isn't active, or another workflow uses the path `invoice`. |
| "Read PDF text" fails with "no binary data" | The file must be sent as form data (`send_invoice.py` does this). |
| Anything else | Send Claude `run_log.txt` or a screenshot. |
