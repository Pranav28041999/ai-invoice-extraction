"""Send an invoice PDF to the running n8n workflow and print the extracted fields.

Usage:
    python send_invoice.py data/invoices/invoice_001.pdf
    python send_invoice.py my_invoice.pdf --url http://localhost:5678/webhook-test/invoice   # n8n test mode
"""

import argparse
import json
from pathlib import Path

import requests

DEFAULT_URL = "http://localhost:5678/webhook/invoice"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path, nargs="+")
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()

    for pdf in args.pdf:
        with open(pdf, "rb") as f:
            resp = requests.post(args.url, files={"file": (pdf.name, f, "application/pdf")}, timeout=300)
        print(f"--- {pdf.name}: HTTP {resp.status_code}")
        try:
            print(json.dumps(resp.json(), indent=2, ensure_ascii=False))
        except ValueError:
            print(resp.text)


if __name__ == "__main__":
    main()
