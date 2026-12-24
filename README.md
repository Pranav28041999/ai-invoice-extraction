# AI Invoice Data Extraction (n8n + local LLM)

An automation that reads invoice PDFs and turns them into clean, structured data, the step an accounts-payable team usually does by hand. For each invoice it extracts the **vendor, invoice number, date, currency, net amount, VAT and total**, checks that the numbers add up, and marks each invoice as **"ready to book"** or **"needs review"**.

It runs completely **locally and for free**: an **n8n** workflow sends the PDF text to an open-source LLM (**Llama 3.2 3B** via **Ollama**). A Python evaluation scores it on **210 labelled invoices in German and English** against a hand-written regex baseline, including **two invoice layouts the rules have never seen**.

**Results at a glance (version 2, 210 fresh invoices):**
- **95% of fields extracted correctly**, and **72% of invoices fully correct and approved automatically**. The rest go to a person for review.
- On **invoice layouts it had never seen**, the LLM got **95% of fields right; the regex rules got 7%**.
- Only **4 of 210 invoices (2%) had an error that wasn't flagged**, down from 71 in version 1, thanks to grounding and arithmetic checks.
- **2.4 seconds per invoice** on a laptop CPU: about 8 minutes for a batch that takes roughly 10 hours to type in by hand (assuming 3 minutes per invoice).

![n8n execution: every step succeeded in 2.4 seconds](docs/n8n_execution.jpg)

## How it works

```mermaid
flowchart LR
    A[Invoice PDF<br/>POST /webhook/invoice] --> B[n8n: Read PDF text]
    B --> C[n8n: Extract fields with LLM<br/>Ollama · Llama 3.2 3B]
    C --> D[n8n: Normalise and check<br/>dates, 1.234,56 vs 1,234.56,<br/>net + VAT = total?]
    D --> E[JSON: fields + issues<br/>ready to book / needs review]
```

| Step | What happens |
| --- | --- |
| 1. Upload | A PDF is posted to the n8n webhook (from a script, an email trigger or a form). |
| 2. Read | n8n's *Extract from File* node pulls the text out of the PDF. |
| 3. Extract | A prompt asks the LLM for JSON with seven fields. It explains German terms (*Rechnungsnummer*, *MwSt.*, *Gesamtbetrag*) and tells the model not to confuse the invoice date with due or delivery dates, or the invoice number with order, customer or PO numbers. Temperature 0 for repeatable answers. |
| 4. Check | A Code node converts dates to `YYYY-MM-DD` and German or English number formats to plain numbers. It then checks that **net + VAT = total**, that the VAT rate is plausible, that the date is sensible and that nothing is missing. Any failed check routes the invoice to a human. |
| 5. Result | The structured result is returned. In production this step would write to an accounting system, a spreadsheet or a database. |

![The n8n workflow](docs/n8n_workflow.jpg)

### Example: one familiar layout and two the rules have never seen, sent through the live n8n workflow

| Invoice | Vendor | Invoice no. | Date | Net | VAT | Total | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| German *Rechnung* (known layout) | Grünwald Reinigungsservice | RE-2026-8925 | 2026-04-09 | 553.15 EUR | 105.10 | 658.25 | ready to book |
| German trade invoice (**new layout**) | Klein & Partner Steuerberatung | B29/7384 | 2026-11-15 | 5,692.40 EUR | 1,081.56 | 6,773.96 | ready to book |
| UK sales invoice (**new layout**) | Brightline Software Ltd | SI72239 | 2026-10-26 | 224.14 GBP | 44.83 | 268.97 | ready to book |

All three are correct. On the UK invoice the vendor appears only in the small print of the footer, and the German one uses the labels *Beleg-Nr.* and *Endbetrag*, which the regex rules don't know.

## The test data

![Sample invoices: five of the seven layouts](docs/sample_invoices.png)

Real invoices contain personal and financial data, so the project generates **210 realistic invoice PDFs** with known correct answers ([`generate_invoices.py`](generate_invoices.py)). All companies and numbers are invented. They cover what makes invoice extraction hard:

- **7 layouts** in German and English: a classic German *Rechnung*, a modern English invoice, a compact German layout, a US invoice, a small-business invoice without VAT (*§ 19 UStG*), and two **held-out layouts** (a German trade invoice with *Beleg-Nr.* / *Endbetrag*, and a UK *Sales Invoice* with a *tax point* date and the vendor named only in the footer).
- **Different formats:** `28.11.2025`, `20 Mar 2025`, `October 23, 2025`, `21/08/2025`; `1.234,56 €`, `€1,234.56`, `EUR 1.390,44`, `£12,499.66`.
- **VAT cases:** 19%, 7%, 20% (UK), US sales tax, 0% reverse charge and VAT-exempt small businesses.
- **Distractors:** due dates, delivery dates, order, customer and PO numbers, and the customer's own VAT ID, all of which a careless extractor might pick up instead of the right value.

The regex baseline ([`extract.py`](extract.py)) was written for the first five layouts **before** the two held-out layouts were added and was not changed afterwards. That gives a fair test of how each approach copes with a supplier whose invoice it has never seen.

## Results

Scored field by field against the known correct values. *Fully correct* means all seven fields were right. *Silent errors* are invoices with a wrong field that passed every check, so they would have been booked without anyone looking. In accounting, that is the number that matters most.

| | Regex rules | LLM, version 1 | **LLM, version 2** |
| --- | --- | --- | --- |
| Fields correct, all 7 layouts | 73.5% | 87.9% | **94.8%** |
| Fields correct, the 5 layouts the rules were written for | **100%** | 86.0% | 95.0% |
| Fields correct, **2 held-out layouts** | 7.1% | 92.6% | **94.5%** |
| Invoices fully correct | 71.4% | 40.5% | **71.9%** |
| Sent to human review | 28.6% | 25.7% | 26.2% |
| **Silent errors** (wrong but not flagged) | **0** | 71 | **4** |
| Time per invoice | instant | 2.3 s | 2.4 s |

Version 1 was scored on one set of 210 invoices and version 2 on a **freshly generated set** (a different random seed), so the fixes weren't tuned to the exact invoices they were scored on. The regex column is from the version 2 set; on the version 1 set the rules scored almost the same (73.0% of fields, 0 silent errors).

![Field accuracy: regex rules vs. LLM](docs/field_accuracy.png)

**What the numbers say:**
- **Rules are perfect on the formats they were written for and useless on anything new.** On the held-out layouts they found almost nothing. They never guessed wrong, though: every failure was flagged. For a company with many suppliers, the LLM's ability to read unfamiliar invoices is the main gain.
- **The LLM needs guard rails.** Version 1 was accurate on most fields but made 71 confident mistakes. Version 2 is useful because of the checks around the model, not just the model itself.

### From version 1 to version 2: what went wrong and what I changed

| Problem in version 1 | Fix in version 2 | Effect |
| --- | --- | --- |
| **Vendor and customer mixed up** (75 invoices): the model often returned the company the invoice was addressed to. | An accounts-payable team knows its own company names, so they're given to the model ("these are always the customer"), and any invoice where the "vendor" is one of them is flagged. | Vendor accuracy 64% → **99%** |
| **Extra words in the invoice number**, e.g. `2561913 Leipzig`, `Rechnung 2025-008` (23 invoices). | Clearer instruction, plus a clean-up step that keeps only the part with digits. | 89% → **94%** |
| **VAT left empty on VAT-exempt invoices** (*§ 19 UStG*, 29 invoices). | Instruction that VAT is 0 when no tax is charged; if net equals total, VAT is set to 0. | 86% → **99.5%** |
| **Wrong or mistyped amounts**, e.g. `1227.68` instead of `2227.68`, or a line item taken as the subtotal. A small model sometimes changes a digit when copying. | **Grounding check:** every amount, invoice number and vendor name must actually appear in the PDF text, otherwise the invoice goes to review. | Silent errors 71 → **4** |

### What still goes wrong

- **The net amount is the weakest field (81%).** On invoices with many line items the model sometimes picks a line item or changes a digit. The grounding and arithmetic checks catch almost all of these, which is why the review rate is about 26%.
- **3 of the 4 silent errors** are invoice dates on the held-out German layout, which writes dates with a two-digit year (`29.09.26`). The model got the day or the year wrong, and the date checks only catch impossible dates.
- **1 silent error** on a VAT-exempt invoice: the model returned a single line item as both net and total. Because both numbers appear in the document and VAT is 0, every check passed.
- A larger model, or a second pass that compares the line items with the totals, are the obvious next steps.

Full numbers: [`results/`](results) (version 2) and [`results_v1/`](results_v1).

## Project files

| File | Purpose |
| --- | --- |
| `generate_invoices.py` | Creates the 210 labelled sample invoices (`data/`) |
| `extract.py` | Extracts fields from one PDF with the LLM or the regex rules, then normalises and checks them |
| `evaluate.py` | Scores both methods per field and per layout, and draws the comparison chart |
| `n8n_workflow.json` | The n8n workflow, ready to import |
| `send_invoice.py` | Sends PDFs to the running n8n workflow |
| `samples/` | A few of the generated invoices to look at |
| `1_run_project.bat` … `4_rerun_version2.bat` | Double-click run scripts for Windows |
| `results/`, `results_v1/` | Metrics, predictions and the comparison chart |
| `SETUP.md` | Setup and run guide |

## Quick start

```bash
pip install -r requirements.txt
ollama pull llama3.2:3b
python generate_invoices.py
python extract.py data/invoices/invoice_001.pdf
python evaluate.py --backend regex
python evaluate.py --resume
```

Then start n8n (Node.js 22), import `n8n_workflow.json`, activate it, and run `python send_invoice.py samples/invoice_181.pdf`. See [SETUP.md](SETUP.md) for details.

## Tech stack

n8n · Ollama · Llama 3.2 · Python · pdfplumber · ReportLab · Matplotlib · Node.js

## Limitations and next steps

- The invoices are generated, digital PDFs. Scanned or photographed invoices would need an OCR step (e.g. Tesseract) or a vision model first.
- Line items are not extracted yet, only the header and totals.
- Next: OCR for scans, an email trigger in n8n (invoice arrives → extracted → appended to Google Sheets), line-item extraction, and comparing larger models.

---

**Author:** Pranav Kumar Amarnath · MSc Artificial Intelligence, BSBI Berlin · [LinkedIn](https://www.linkedin.com/in/pranav-kumar2804) · Related project: [AI support ticket triage](https://github.com/Pranav28041999/ai-support-ticket-triage)
