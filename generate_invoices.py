"""Generate a labelled set of realistic sample invoices (PDF) for testing extraction.

Seven different layouts in German and English (two of them held out for testing), with the details real invoices have:
different date and number formats (1.234,56 vs 1,234.56), several currencies, 19% / 7% /
0% VAT (reverse charge, small-business exemption), and "distractor" values such as due dates,
customer numbers and order numbers that an extractor must not confuse with the real fields.

All companies, people and numbers are invented. The correct answers are saved to
data/ground_truth.csv so extraction can be scored automatically.

Usage:
    python generate_invoices.py              # 210 invoices (30 per layout, 7 layouts)
    python generate_invoices.py --per-layout 10
"""

import argparse
import csv
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

DATA_DIR = Path(__file__).parent / "data"
W, H = A4

VENDORS_DE = [
    ("Müller Bürobedarf GmbH", "Hauptstraße 12", "10115 Berlin"),
    ("Nordlicht Logistik GmbH", "Hafenweg 4", "20457 Hamburg"),
    ("Berliner Druckwerk UG", "Oranienstraße 88", "10969 Berlin"),
    ("Schneider IT-Service", "Lindenallee 23", "50668 Köln"),
    ("Klein & Partner Steuerberatung", "Marktplatz 7", "80331 München"),
    ("Café Hansen KG", "Bergstraße 15", "69120 Heidelberg"),
    ("Weber Elektrotechnik GmbH", "Industriestraße 31", "70565 Stuttgart"),
    ("Grünwald Reinigungsservice", "Am Park 2", "04109 Leipzig"),
]
VENDORS_EN = [
    ("Brightline Software Ltd", "14 Albion Street", "Leeds LS1 6HX, UK"),
    ("Greenleaf Office Supplies", "220 Market Street", "San Francisco, CA 94105, USA"),
    ("Atlas Cloud Hosting B.V.", "Keizersgracht 101", "1015 CJ Amsterdam, NL"),
    ("Northwind Consulting GmbH", "Friedrichstraße 68", "10117 Berlin"),
    ("Bluepeak Design Studio", "9 Carver Lane", "Bristol BS1 4QA, UK"),
    ("Orbit Data Labs Inc.", "500 Pine Avenue", "Austin, TX 78701, USA"),
]
CUSTOMERS = [
    ("Acme Analytics GmbH", "Torstraße 140", "10119 Berlin"),
    ("Spreeblick Media GmbH", "Schlesische Str. 26", "10997 Berlin"),
    ("Havel Health Tech GmbH", "Potsdamer Platz 1", "10785 Berlin"),
]
ITEMS_DE = [
    ("Druckerpapier A4, 500 Blatt", 4.99, 39.0), ("Toner schwarz", 39.0, 129.0),
    ("IT-Support (Stunde)", 65.0, 120.0), ("Wartungspauschale", 89.0, 450.0),
    ("Transport Berlin–Hamburg", 180.0, 950.0), ("Visitenkarten 500 Stk.", 29.0, 79.0),
    ("Beratungsleistung (Stunde)", 95.0, 180.0), ("Kaffee-Catering Meeting", 45.0, 320.0),
    ("Büroreinigung monatlich", 240.0, 890.0), ("Netzwerkkabel Cat6, 10 m", 8.5, 19.9),
]
ITEMS_EN = [
    ("Software licence (annual)", 240.0, 2400.0), ("Consulting (hour)", 90.0, 160.0),
    ("Cloud server, monthly", 49.0, 390.0), ("Logo design package", 350.0, 1200.0),
    ("Data pipeline setup", 800.0, 3200.0), ("Support plan, monthly", 99.0, 499.0),
    ("Workshop (half day)", 600.0, 1500.0), ("Office chairs", 129.0, 349.0),
]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December"]
MONTHS_EN_SHORT = [m[:3] for m in MONTHS_EN]


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fmt_de(x: Decimal) -> str:
    s = f"{x:,.2f}"  # 1,234.56
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_en(x: Decimal) -> str:
    return f"{x:,.2f}"


def make_lines(rng, items, max_lines=6):
    lines = []
    for desc, lo, hi in rng.sample(items, rng.randint(1, min(max_lines, len(items)))):
        qty = rng.choice([1, 1, 1, 2, 3, 4, 5, 10])
        unit = money(rng.uniform(lo, hi))
        lines.append((desc, qty, unit, money(unit * qty)))
    return lines


def totals(lines, rate):
    net = sum((l[3] for l in lines), Decimal("0.00"))
    vat = money(net * Decimal(rate) / 100)
    return net, vat, net + vat


class Page:
    def __init__(self, path):
        self.c = canvas.Canvas(str(path), pagesize=A4)

    def text(self, x, y, s, size=10, bold=False, right=False):
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        (self.c.drawRightString if right else self.c.drawString)(x, y, s)

    def line(self, y, x0=50, x1=W - 50):
        self.c.setLineWidth(0.5)
        self.c.line(x0, y, x1, y)

    def table(self, y, header, rows, cols, size=9):
        for (x, align), h in zip(cols, header):
            self.text(x, y, h, size, bold=True, right=align == "r")
        y -= 6
        self.line(y)
        for row in rows:
            y -= 15
            for (x, align), v in zip(cols, row):
                self.text(x, y, v, size, right=align == "r")
        y -= 8
        self.line(y)
        return y

    def save(self):
        self.c.showPage()
        self.c.save()


def layout_de_classic(p, rng, inv_date):
    v, cust = rng.choice(VENDORS_DE), rng.choice(CUSTOMERS)
    rate = rng.choice([19, 19, 19, 7])
    lines = make_lines(rng, ITEMS_DE)
    net, vat, total = totals(lines, rate)
    number = f"RE-{inv_date.year}-{rng.randint(100, 9999):04d}"
    p.text(50, H - 60, v[0], 14, bold=True)
    p.text(50, H - 76, f"{v[1]} · {v[2]}", 9)
    p.text(50, H - 140, cust[0]); p.text(50, H - 153, cust[1]); p.text(50, H - 166, cust[2])
    p.text(W - 50, H - 140, f"Rechnungsnummer: {number}", 10, right=True)
    p.text(W - 50, H - 155, f"Rechnungsdatum: {inv_date:%d.%m.%Y}", 10, right=True)
    p.text(W - 50, H - 170, f"Kundennummer: K-{rng.randint(10000, 99999)}", 10, right=True)
    p.text(W - 50, H - 185, f"Lieferdatum: {inv_date - timedelta(days=rng.randint(1, 10)):%d.%m.%Y}", 10, right=True)
    p.text(50, H - 230, "RECHNUNG", 16, bold=True)
    rows = [(str(i), d, str(q), f"{fmt_de(u)} €", f"{fmt_de(t)} €") for i, (d, q, u, t) in enumerate(lines, 1)]
    y = p.table(H - 265, ["Pos.", "Beschreibung", "Menge", "Einzelpreis", "Gesamt"], rows,
                [(50, "l"), (85, "l"), (330, "r"), (430, "r"), (W - 50, "r")])
    p.text(400, y - 20, "Nettobetrag"); p.text(W - 50, y - 20, f"{fmt_de(net)} €", right=True)
    p.text(400, y - 35, f"zzgl. {rate}% MwSt."); p.text(W - 50, y - 35, f"{fmt_de(vat)} €", right=True)
    p.text(400, y - 55, "Gesamtbetrag", bold=True); p.text(W - 50, y - 55, f"{fmt_de(total)} €", bold=True, right=True)
    due = inv_date + timedelta(days=14)
    p.text(50, y - 100, f"Zahlbar ohne Abzug bis zum {due:%d.%m.%Y}.", 9)
    p.text(50, 60, f"{v[0]} · Steuernummer 27/{rng.randint(100, 999)}/{rng.randint(10000, 99999)} · Amtsgericht {v[2].split()[-1]}", 8)
    return dict(vendor_name=v[0], invoice_number=number, currency="EUR", net=net, vat=vat, total=total)


def layout_en_modern(p, rng, inv_date):
    v, cust = rng.choice(VENDORS_EN), rng.choice(CUSTOMERS)
    currency, sym = {"UK": ("GBP", "£"), "USA": ("USD", "$")}.get(v[2].split()[-1], ("EUR", "€"))
    reverse = currency == "EUR" and v[2].endswith("NL") or rng.random() < 0.15
    rate = 0 if reverse else (20 if currency == "GBP" else 0 if currency == "USD" else 19)
    lines = make_lines(rng, ITEMS_EN, 4)
    net, vat, total = totals(lines, rate)
    number = f"INV-{rng.randint(1000, 99999)}"
    p.text(50, H - 70, "INVOICE", 26, bold=True)
    p.text(W - 50, H - 60, v[0], 12, bold=True, right=True)
    p.text(W - 50, H - 74, v[1], 9, right=True); p.text(W - 50, H - 86, v[2], 9, right=True)
    p.text(50, H - 120, f"Invoice # {number}")
    p.text(50, H - 135, f"Issue date: {inv_date.day} {MONTHS_EN_SHORT[inv_date.month - 1]} {inv_date.year}")
    due = inv_date + timedelta(days=30)
    p.text(50, H - 150, f"Due date: {due.day} {MONTHS_EN_SHORT[due.month - 1]} {due.year}")
    p.text(50, H - 165, f"PO number: PO-{rng.randint(10000, 99999)}")
    p.text(320, H - 120, "Bill to", bold=True)
    p.text(320, H - 135, cust[0]); p.text(320, H - 150, cust[1]); p.text(320, H - 165, cust[2])
    rows = [(d, str(q), f"{sym}{fmt_en(u)}", f"{sym}{fmt_en(t)}") for d, q, u, t in lines]
    y = p.table(H - 210, ["Description", "Qty", "Unit price", "Amount"], rows,
                [(50, "l"), (330, "r"), (430, "r"), (W - 50, "r")])
    p.text(400, y - 20, "Subtotal"); p.text(W - 50, y - 20, f"{sym}{fmt_en(net)}", right=True)
    tax_label = "VAT (0%) – reverse charge" if reverse else f"{'Sales tax' if currency == 'USD' else 'VAT'} ({rate}%)"
    p.text(330, y - 35, tax_label); p.text(W - 50, y - 35, f"{sym}{fmt_en(vat)}", right=True)
    p.text(400, y - 55, "Total due", bold=True); p.text(W - 50, y - 55, f"{sym}{fmt_en(total)}", bold=True, right=True)
    p.text(50, 60, "Thank you for your business. Please quote the invoice number with your payment.", 8)
    return dict(vendor_name=v[0], invoice_number=number, currency=currency, net=net, vat=vat, total=total)


def layout_de_compact(p, rng, inv_date):
    v, cust = rng.choice(VENDORS_DE), rng.choice(CUSTOMERS)
    rate = rng.choice([19, 7])
    lines = make_lines(rng, ITEMS_DE, 4)
    net, vat, total = totals(lines, rate)
    number = f"{inv_date:%y}{rng.randint(10000, 99999)}"
    p.text(50, H - 55, f"{v[0]} | {v[1]} | {v[2]}", 8)
    p.text(50, H - 70, cust[0]); p.text(50, H - 83, cust[1]); p.text(50, H - 96, cust[2])
    p.text(50, H - 140, f"Rechnung Nr. {number}", 13, bold=True)
    p.text(W - 50, H - 140, f"{v[2].split()[-1]}, den {inv_date:%d.%m.%Y}", 10, right=True)
    p.text(50, H - 160, f"Auftrag Nr. A{rng.randint(1000, 9999)} vom {inv_date - timedelta(days=rng.randint(5, 30)):%d.%m.%Y}", 9)
    rows = [(d, f"{q} Stk.", f"EUR {fmt_de(t)}") for d, q, u, t in lines]
    y = p.table(H - 195, ["Leistung", "Anzahl", "Betrag"], rows, [(50, "l"), (380, "r"), (W - 50, "r")])
    p.text(330, y - 20, "Summe netto"); p.text(W - 50, y - 20, f"EUR {fmt_de(net)}", right=True)
    p.text(330, y - 35, f"USt {rate} %"); p.text(W - 50, y - 35, f"EUR {fmt_de(vat)}", right=True)
    p.text(330, y - 55, "Rechnungsbetrag", bold=True); p.text(W - 50, y - 55, f"EUR {fmt_de(total)}", bold=True, right=True)
    p.text(50, y - 100, "Bitte überweisen Sie den Betrag innerhalb von 10 Tagen.", 9)
    p.text(50, y - 115, "Mit freundlichen Grüßen", 9)
    return dict(vendor_name=v[0], invoice_number=number, currency="EUR", net=net, vat=vat, total=total)


def layout_en_us(p, rng, inv_date):
    v = rng.choice([x for x in VENDORS_EN if x[2].endswith("USA")])
    cust = rng.choice(CUSTOMERS)
    rate = rng.choice([0, 6.25, 8.25])
    lines = make_lines(rng, ITEMS_EN, 5)
    net, vat, total = totals(lines, rate)
    number = f"{rng.randint(100000, 999999)}"
    p.text(50, H - 60, v[0].upper(), 15, bold=True)
    p.text(50, H - 75, f"{v[1]}, {v[2]}", 9)
    p.text(W - 50, H - 60, "Invoice", 18, bold=True, right=True)
    p.text(W - 50, H - 80, f"Invoice No: {number}", right=True)
    p.text(W - 50, H - 95, f"Date: {MONTHS_EN[inv_date.month - 1]} {inv_date.day}, {inv_date.year}", right=True)
    p.text(W - 50, H - 110, f"Order No: {rng.randint(10000, 99999)}", right=True)
    p.text(W - 50, H - 125, f"Customer ID: C{rng.randint(1000, 9999)}", right=True)
    p.text(50, H - 125, "Sold to:", bold=True); p.text(50, H - 140, cust[0]); p.text(50, H - 155, cust[2])
    rows = [(str(q), d, fmt_en(u), fmt_en(t)) for d, q, u, t in lines]
    y = p.table(H - 200, ["Qty", "Item", "Price (USD)", "Line total (USD)"], rows,
                [(50, "l"), (90, "l"), (400, "r"), (W - 50, "r")])
    p.text(380, y - 20, "Subtotal:"); p.text(W - 50, y - 20, fmt_en(net), right=True)
    p.text(380, y - 35, f"Tax ({rate}%):"); p.text(W - 50, y - 35, fmt_en(vat), right=True)
    p.text(380, y - 55, "Amount due (USD):", bold=True); p.text(W - 50, y - 55, f"${fmt_en(total)}", bold=True, right=True)
    p.text(50, y - 100, "Terms: Net 30. Late payments subject to 1.5% monthly fee.", 9)
    return dict(vendor_name=v[0], invoice_number=number, currency="USD", net=net, vat=vat, total=total)


def layout_de_kleinunternehmer(p, rng, inv_date):
    first = rng.choice(["Anna", "Jonas", "Lea", "Mehmet", "Sofia", "Paul"])
    last = rng.choice(["Becker", "Wagner", "Yilmaz", "Hoffmann", "Richter", "Krause"])
    trade = rng.choice(["Fotografie", "Webdesign", "Übersetzungen", "Grafikdesign", "Hausmeisterservice"])
    vendor = f"{first} {last} {trade}"
    cust = rng.choice(CUSTOMERS)
    lines = make_lines(rng, ITEMS_DE, 3)
    net, vat, total = totals(lines, 0)
    number = f"{inv_date.year}-{rng.randint(1, 120):03d}"
    p.text(W - 50, H - 60, vendor, 12, bold=True, right=True)
    p.text(W - 50, H - 74, f"{rng.choice(['Gartenweg', 'Rosenstraße', 'Kiefernweg'])} {rng.randint(1, 60)}, 1{rng.randint(1000, 4999)} Berlin", 9, right=True)
    p.text(W - 50, H - 86, f"Tel. 030 {rng.randint(1000000, 9999999)}", 9, right=True)
    p.text(50, H - 130, cust[0]); p.text(50, H - 143, cust[1]); p.text(50, H - 156, cust[2])
    p.text(50, H - 200, f"Rechnung {number}", 14, bold=True)
    p.text(50, H - 218, f"Datum: {inv_date:%d.%m.%Y}     Leistungszeitraum: {MONTHS_DE[inv_date.month - 1]} {inv_date.year}", 10)
    rows = [(d, str(q), f"{fmt_de(t)} €") for d, q, u, t in lines]
    y = p.table(H - 250, ["Leistung", "Menge", "Betrag"], rows, [(50, "l"), (380, "r"), (W - 50, "r")])
    p.text(380, y - 25, "Gesamt", bold=True); p.text(W - 50, y - 25, f"{fmt_de(total)} €", bold=True, right=True)
    p.text(50, y - 60, "Gemäß § 19 UStG wird keine Umsatzsteuer berechnet.", 9)
    return dict(vendor_name=vendor, invoice_number=number, currency="EUR", net=net, vat=vat, total=total)


def layout_holdout_de_trade(p, rng, inv_date):
    """Held-out layout: different labels, vendor name not on the first line."""
    v, cust = rng.choice(VENDORS_DE), rng.choice(CUSTOMERS)
    lines = make_lines(rng, ITEMS_DE, 5)
    net, vat, total = totals(lines, 19)
    number = f"B{rng.randint(10, 99)}/{rng.randint(1000, 9999)}"
    p.text(W - 50, H - 45, "Seite 1 von 1", 8, right=True)
    p.text(50, H - 60, "Ihr Partner für Qualität seit 1998", 9)
    p.text(50, H - 80, v[0], 13, bold=True)
    p.text(50, H - 120, "An:", 9); p.text(50, H - 133, cust[0]); p.text(50, H - 146, cust[2])
    p.text(330, H - 120, "Beleg-Nr.", 9); p.text(W - 50, H - 120, number, 9, right=True)
    p.text(330, H - 133, "Belegdatum", 9); p.text(W - 50, H - 133, f"{inv_date:%d.%m.%y}", 9, right=True)
    p.text(330, H - 146, "Fälligkeit", 9); p.text(W - 50, H - 146, f"{inv_date + timedelta(days=21):%d.%m.%y}", 9, right=True)
    p.text(330, H - 159, "Ihre Ust-IdNr.", 9); p.text(W - 50, H - 159, f"DE{rng.randint(100000000, 999999999)}", 9, right=True)
    rows = [(d, str(q), fmt_de(u), fmt_de(t)) for d, q, u, t in lines]
    y = p.table(H - 200, ["Artikel / Leistung", "Menge", "E-Preis", "Summe"], rows,
                [(50, "l"), (330, "r"), (430, "r"), (W - 50, "r")])
    p.text(330, y - 20, "Zwischensumme"); p.text(W - 50, y - 20, fmt_de(net), right=True)
    p.text(330, y - 35, "Mehrwertsteuer 19 %"); p.text(W - 50, y - 35, fmt_de(vat), right=True)
    p.text(330, y - 55, "Endbetrag in Euro", bold=True); p.text(W - 50, y - 55, fmt_de(total), bold=True, right=True)
    return dict(vendor_name=v[0], invoice_number=number, currency="EUR", net=net, vat=vat, total=total)


def layout_holdout_uk(p, rng, inv_date):
    """Held-out layout: UK style, 'tax point' date, vendor named in the footer."""
    v = rng.choice([x for x in VENDORS_EN if x[2].endswith("UK")])
    cust = rng.choice(CUSTOMERS)
    lines = make_lines(rng, ITEMS_EN, 4)
    net, vat, total = totals(lines, 20)
    number = f"{rng.choice(['SI', 'TX', 'BL'])}{rng.randint(10000, 99999)}"
    p.text(50, H - 60, "SALES INVOICE", 18, bold=True)
    p.text(50, H - 90, f"Customer: {cust[0]}, {cust[2]}", 9)
    p.text(50, H - 115, f"Account ref: {cust[0][:4].upper()}{rng.randint(10, 99)}", 9)
    p.text(320, H - 90, f"Our ref: {number}", 9)
    p.text(320, H - 103, f"Tax point: {inv_date:%d/%m/%Y}", 9)
    p.text(320, H - 116, f"Payment terms: 14 days", 9)
    rows = [(d, str(q), fmt_en(t)) for d, q, u, t in lines]
    y = p.table(H - 160, ["Details", "Units", "Net £"], rows, [(50, "l"), (380, "r"), (W - 50, "r")])
    p.text(330, y - 20, "Net"); p.text(W - 50, y - 20, f"£{fmt_en(net)}", right=True)
    p.text(330, y - 35, "VAT @ 20%"); p.text(W - 50, y - 35, f"£{fmt_en(vat)}", right=True)
    p.text(330, y - 55, "Balance to pay", bold=True); p.text(W - 50, y - 55, f"£{fmt_en(total)}", bold=True, right=True)
    p.text(50, 75, f"{v[0]} · Registered office: {v[1]}, {v[2]}", 8)
    p.text(50, 63, f"VAT reg. no. GB {rng.randint(100, 999)} {rng.randint(1000, 9999)} {rng.randint(10, 99)}", 8)
    return dict(vendor_name=v[0], invoice_number=number, currency="GBP", net=net, vat=vat, total=total)


MONTHS_DE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
             "September", "Oktober", "November", "Dezember"]
LAYOUTS = {
    "de_classic": layout_de_classic,
    "en_modern": layout_en_modern,
    "de_compact": layout_de_compact,
    "en_us": layout_en_us,
    "de_small_business": layout_de_kleinunternehmer,
    # Held-out layouts: the regex rules in extract.py were written before these existed,
    # so they show how each method copes with an invoice format it has never seen.
    "holdout_de_trade": layout_holdout_de_trade,
    "holdout_uk": layout_holdout_uk,
}
FIELDS = ["file", "layout", "vendor_name", "invoice_number", "invoice_date", "currency",
          "net_amount", "vat_amount", "total_amount"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-layout", type=int, default=30)
    parser.add_argument("--seed", type=int, default=11,
                        help="random seed. Version 1 was scored on seed 7; version 2 on a fresh set (seed 11)")
    parser.add_argument("--out", type=Path, default=DATA_DIR)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    pdf_dir = args.out / "invoices"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    rows, n = [], 0
    for name, fn in LAYOUTS.items():
        for _ in range(args.per_layout):
            n += 1
            inv_date = date(2025, 1, 1) + timedelta(days=rng.randint(0, 700))
            fname = f"invoice_{n:03d}.pdf"
            page = Page(pdf_dir / fname)
            truth = fn(page, rng, inv_date)
            page.save()
            rows.append({
                "file": fname, "layout": name, "vendor_name": truth["vendor_name"],
                "invoice_number": truth["invoice_number"], "invoice_date": inv_date.isoformat(),
                "currency": truth["currency"], "net_amount": f"{truth['net']:.2f}",
                "vat_amount": f"{truth['vat']:.2f}", "total_amount": f"{truth['total']:.2f}",
            })
    with open(args.out / "ground_truth.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Created {len(rows)} invoices in {pdf_dir} and labels in {args.out / 'ground_truth.csv'}")


if __name__ == "__main__":
    main()
