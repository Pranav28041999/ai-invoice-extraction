"""Extract structured fields from an invoice PDF with a local LLM (Ollama) or with regex rules.

Fields: vendor_name, invoice_number, invoice_date (YYYY-MM-DD), currency,
net_amount, vat_amount, total_amount. Each result is checked (does net + VAT = total?
is the date valid? is anything missing?) and flagged for a human when a check fails.

Usage:
    python extract.py data/invoices/invoice_001.pdf
    python extract.py data/invoices/invoice_001.pdf --backend regex
"""

import argparse
import json
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

import requests

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")
# In accounts payable you know which companies the invoices are addressed to, so the extractor
# can be told "the vendor is never one of these". Set OWN_COMPANIES to change the list.
OWN_COMPANIES = [c.strip() for c in os.environ.get(
    "OWN_COMPANIES", "Acme Analytics GmbH;Spreeblick Media GmbH;Havel Health Tech GmbH").split(";") if c.strip()]
FIELDS = ["vendor_name", "invoice_number", "invoice_date", "currency",
          "net_amount", "vat_amount", "total_amount"]

SYSTEM_PROMPT_TEMPLATE = """You extract data from invoices received by our companies. The invoice text may be German or English.
Our companies are: {own}. They are always the CUSTOMER, never the vendor.
Return only a JSON object with exactly these keys:
- "vendor_name": the company or person who ISSUED the invoice (the seller). Never one of our companies, and never the
  name after "Bill to", "Sold to", "Customer" or "An:". The vendor is often in the letterhead or the footer.
- "invoice_number": only the invoice's own number itself (e.g. RE-2026-0412), without words like "Rechnung" or a city,
  and not an order, customer, PO, account or tax number
- "invoice_date": the date the invoice was issued, as YYYY-MM-DD; not the due date, delivery date or order date
- "currency": ISO code, e.g. EUR, USD or GBP (€ = EUR, $ = USD, £ = GBP)
- "net_amount": total before tax
- "vat_amount": the tax amount (VAT, MwSt., USt, sales tax); 0 if no tax is charged
- "total_amount": the final amount payable, including tax
Write amounts as plain numbers with a dot as the decimal separator and no thousands separator, e.g. 1234.56.
German terms: Rechnungsnummer / Rechnung Nr. = invoice number; Rechnungsdatum / Datum = invoice date;
Nettobetrag / Summe netto = net amount; MwSt. / USt = VAT; Gesamtbetrag / Rechnungsbetrag / Gesamt = total.
German numbers use a comma for decimals: 1.234,56 means 1234.56.
If no tax is charged (e.g. "§ 19 UStG", reverse charge, 0%), vat_amount is 0.
Copy numbers digit by digit from the text. If a value is not on the invoice, use null. Do not guess."""
SYSTEM_PROMPT = SYSTEM_PROMPT_TEMPLATE.format(own=", ".join(OWN_COMPANIES))

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MONTHS.update({"mär": 3, "mrz": 3, "mai": 5, "okt": 10, "dez": 12})


# ---------- text ----------

def pdf_text(path) -> str:
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


# ---------- normalising values ----------

def parse_amount(value):
    """'1.234,56 €' / '€1,234.56' / 1234.56 -> 1234.56 (float) or None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    s = re.sub(r"[^\d,.\-]", "", str(value))
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:  # whichever comes last is the decimal separator
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if re.search(r",\d{1,2}$", s) else s.replace(",", "")
    elif s.count(".") > 1 or re.search(r"\.\d{3}$", s):
        s = s.replace(".", "")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def parse_date(value):
    """Many date styles -> 'YYYY-MM-DD' or None."""
    if not value:
        return None
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    m = re.search(r"(\d{1,2})\.?\s+([A-Za-zäÄ]{3,})\.?\s+(\d{4})", s)  # 3 Nov 2026 / 3. November 2026
    if m and m.group(2)[:3].lower() in MONTHS:
        return _iso(int(m.group(3)), MONTHS[m.group(2)[:3].lower()], int(m.group(1)))
    m = re.search(r"([A-Za-z]{3,})\.?\s+(\d{1,2}),?\s+(\d{4})", s)  # November 3, 2026
    if m and m.group(1)[:3].lower() in MONTHS:
        return _iso(int(m.group(3)), MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
    return None


def _iso(y, m, d):
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def normalise(raw: dict) -> dict:
    out = {}
    out["vendor_name"] = (str(raw.get("vendor_name") or "").strip() or None)
    num = str(raw.get("invoice_number") or "").strip().lstrip("#").strip()
    if " " in num:  # "Rechnung 2025-008" / "2561913 Leipzig" -> the part that contains digits
        parts = [p for p in num.split() if re.search(r"\d", p)]
        num = parts[0] if parts else num
    out["invoice_number"] = num or None
    out["invoice_date"] = parse_date(raw.get("invoice_date"))
    cur = str(raw.get("currency") or "").strip().upper()
    out["currency"] = {"€": "EUR", "$": "USD", "£": "GBP", "EURO": "EUR"}.get(cur, cur) or None
    for k in ("net_amount", "vat_amount", "total_amount"):
        out[k] = parse_amount(raw.get(k))
    if out["vat_amount"] is None and out["net_amount"] is not None and out["net_amount"] == out["total_amount"]:
        out["vat_amount"] = 0.0  # no tax charged
    return out


def amounts_in(text: str) -> set:
    return {a for a in (parse_amount(t) for t in re.findall(r"\d[\d.,]*\d|\d", text)) if a is not None}


def squash(s) -> str:
    return re.sub(r"[^\w]", "", str(s).casefold())


def validate(d: dict, text: str = "") -> list:
    """Return a list of problems; an empty list means the extraction passed every check."""
    issues = [f"missing {k}" for k in FIELDS if d.get(k) in (None, "")]
    if d.get("vendor_name") and squash(d["vendor_name"]) in {squash(c) for c in OWN_COMPANIES}:
        issues.append("vendor is one of our own companies (probably the customer)")
    if text:  # grounding: everything extracted must actually be in the document
        found = amounts_in(text)
        for k in ("net_amount", "vat_amount", "total_amount"):
            v = d.get(k)
            if v and not any(abs(v - a) <= 0.011 for a in found):
                issues.append(f"{k} {v} does not appear in the document")
        flat = squash(text)
        for k in ("invoice_number", "vendor_name"):
            if d.get(k) and squash(d[k]) not in flat:
                issues.append(f"{k} '{d[k]}' does not appear in the document")
    net, vat, total = d.get("net_amount"), d.get("vat_amount"), d.get("total_amount")
    if None not in (net, vat, total) and abs(net + vat - total) > 0.02:
        issues.append(f"net + VAT ({net + vat:.2f}) does not equal total ({total:.2f})")
    if net and vat and not 0 <= vat / net <= 0.25:
        issues.append(f"unusual VAT rate ({vat / net:.0%})")
    if d.get("invoice_date"):
        y = int(d["invoice_date"][:4])
        if not 2000 <= y <= date.today().year + 1:
            issues.append("invoice date looks wrong")
    if d.get("currency") and d["currency"] not in {"EUR", "USD", "GBP", "CHF"}:
        issues.append(f"unknown currency {d['currency']}")
    return issues


def finish(d: dict, text: str = "") -> dict:
    issues = validate(d, text)
    return {**d, "issues": issues, "needs_review": bool(issues)}


# ---------- extractors ----------

def extract_ollama(text: str, model: str = DEFAULT_MODEL, url: str = OLLAMA_URL) -> dict:
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Invoice text:\n\n{text}"},
        ],
    }
    resp = requests.post(f"{url}/api/chat", json=payload, timeout=300)
    resp.raise_for_status()
    raw = json.loads(resp.json()["message"]["content"])
    return finish(normalise(raw), text)


AMOUNT = r"([$€£]?\s?-?\d[\d.,]*\d|\d)"
LABELS = {
    "invoice_number": [r"Rechnungsnummer:?\s*(\S+)", r"Rechnung\s+Nr\.?\s*(\S+)", r"Invoice\s*(?:No\b|Number\b|#)\.?:?\s*#?\s*(\S+)",
                       r"^Rechnung\s+(\d[\w-]+)"],
    "invoice_date": [r"Rechnungsdatum:?\s*([\d.]+)", r"Issue date:?\s*(.+?\d{4})", r"^Date:?\s*(.+?\d{4})",
                     r"Datum:?\s*([\d.]+\d{4})", r"den\s+([\d.]+\d{4})"],
    "net_amount": [r"(?:Nettobetrag|Summe netto|Subtotal):?\s*(?:EUR\s*)?" + AMOUNT],
    "vat_amount": [r"(?:MwSt\.|USt\s*\d+\s*%|VAT\s*\(.*?\)|Tax\s*\(.*?\)):?\s*(?:EUR\s*)?" + AMOUNT],
    "total_amount": [r"(?:Gesamtbetrag|Rechnungsbetrag|Total due|Amount due(?: \(\w+\))?|^Gesamt):?\s*(?:EUR\s*)?" + AMOUNT],
}


def extract_regex(text: str) -> dict:
    """Baseline: hand-written rules for the labels that appear on common invoices."""
    raw = {}
    for field, patterns in LABELS.items():
        for p in patterns:
            m = re.search(p, text, re.IGNORECASE | re.MULTILINE)
            if m:
                raw[field] = m.group(1).strip()
                break
    if "§ 19 UStG" in text and "vat_amount" not in raw:
        raw["vat_amount"] = 0
        raw["net_amount"] = raw.get("net_amount", raw.get("total_amount"))
    first_line = text.strip().splitlines()[0] if text.strip() else ""
    raw["vendor_name"] = re.sub(r"\binvoice\b", "", first_line.split("|")[0], flags=re.IGNORECASE).strip()  # vendor is usually first
    raw["currency"] = ("EUR" if re.search(r"€|EUR", text) else "GBP" if "£" in text
                       else "USD" if re.search(r"\$|USD", text) else None)
    return finish(normalise(raw), text)


def extract(path, backend: str = "ollama", model: str = DEFAULT_MODEL) -> dict:
    text = pdf_text(path)
    if backend == "regex":
        return extract_regex(text)
    return extract_ollama(text, model=model)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--backend", choices=["ollama", "regex"], default="ollama")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    if not args.pdf.exists():
        sys.exit(f"File not found: {args.pdf}")
    print(json.dumps(extract(args.pdf, args.backend, args.model), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
