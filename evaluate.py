"""Score invoice extraction against the ground-truth labels.

Usage:
    python evaluate.py --backend regex            # rule-based baseline (seconds)
    python evaluate.py --limit 10                 # quick LLM check
    python evaluate.py --resume                   # full LLM run; continues if interrupted

Writes results/<backend>/predictions.csv and metrics.json. When both backends have run,
it also draws results/field_accuracy.png comparing them.
"""

import argparse
import csv
import json
import re
import time
from pathlib import Path

from extract import DEFAULT_MODEL, FIELDS, extract

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"
AMOUNTS = {"net_amount", "vat_amount", "total_amount"}


def same(field, pred, true) -> bool:
    if pred in (None, ""):
        return False
    if field in AMOUNTS:
        try:
            return abs(float(pred) - float(true)) <= 0.011
        except ValueError:
            return False
    if field == "vendor_name":
        norm = lambda s: re.sub(r"[^\w]", "", str(s).casefold())
        return norm(pred) == norm(true)
    if field == "invoice_number":
        return str(pred).strip().lstrip("#").casefold() == str(true).casefold()
    return str(pred).strip() == str(true).strip()


def load_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def score(rows):
    n = len(rows)
    if not n:
        return {}
    per_field = {f: round(sum(r[f"ok_{f}"] == "1" for r in rows) / n, 4) for f in FIELDS}
    all_ok = [all(r[f"ok_{f}"] == "1" for f in FIELDS) for r in rows]
    flagged = [r["needs_review"] == "True" for r in rows]
    wrong = [not ok for ok in all_ok]
    return {
        "invoices": n,
        "field_accuracy": per_field,
        "mean_field_accuracy": round(sum(per_field.values()) / len(FIELDS), 4),
        "all_fields_correct": round(sum(all_ok) / n, 4),
        "flagged_for_review": round(sum(flagged) / n, 4),
        "silent_errors": sum(w and not fl for w, fl in zip(wrong, flagged)),
        "auto_approved_and_correct": round(sum(ok and not fl for ok, fl in zip(all_ok, flagged)) / n, 4),
    }


def draw_chart():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    metrics = {}
    for backend, label in (("regex", "Regex rules"), ("ollama", "LLM (Llama 3.2 3B)")):
        p = RESULTS_DIR / backend / "metrics.json"
        if p.exists():
            metrics[label] = json.loads(p.read_text())
    if len(metrics) < 2:
        return
    names = ["Vendor", "Invoice no.", "Date", "Currency", "Net", "VAT", "Total"]
    colors = {"Regex rules": "#9aa5b1", "LLM (Llama 3.2 3B)": "#2f6fdb"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, subset, title in zip(axes, ("seen_layouts", "held_out_layouts"),
                                 ("Layouts the rules were written for", "New layouts (held out)")):
        width = 0.38
        for i, (label, m) in enumerate(metrics.items()):
            vals = [m[subset]["field_accuracy"][f] * 100 for f in FIELDS]
            xs = [x + (i - 0.5) * width for x in range(len(FIELDS))]
            ax.bar(xs, vals, width, label=label, color=colors[label])
        ax.set_xticks(range(len(FIELDS)), names, fontsize=9)
        ax.set_title(title, fontsize=11)
        ax.set_ylim(0, 105)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylabel("Fields correct (%)")
    axes[0].legend(frameon=False, fontsize=9, loc="lower left")
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "field_accuracy.png", dpi=110)
    print(f"Chart saved to {RESULTS_DIR / 'field_accuracy.png'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--backend", choices=["ollama", "regex"], default="ollama")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--limit", type=int, help="only the first N invoices")
    parser.add_argument("--resume", action="store_true", help="skip invoices already in predictions.csv")
    parser.add_argument("--manual-minutes", type=float, default=3.0,
                        help="assumed minutes to type one invoice into a system by hand")
    args = parser.parse_args()

    truth = load_rows(DATA_DIR / "ground_truth.csv")
    if args.limit:
        truth = truth[: args.limit]
    out_dir = RESULTS_DIR / args.backend
    out_dir.mkdir(parents=True, exist_ok=True)
    pred_path = out_dir / "predictions.csv"

    done = {r["file"]: r for r in load_rows(pred_path)} if args.resume and pred_path.exists() else {}
    cols = (["file", "layout"] + [f"pred_{f}" for f in FIELDS] + [f"ok_{f}" for f in FIELDS]
            + ["needs_review", "issues", "seconds", "error"])
    rows = []
    with open(pred_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        for i, t in enumerate(truth, 1):
            if t["file"] in done:
                row = done[t["file"]]
            else:
                start, err = time.time(), ""
                try:
                    pred = extract(DATA_DIR / "invoices" / t["file"], args.backend, args.model)
                except Exception as e:  # keep going; a failed invoice counts as wrong and flagged
                    pred, err = {"issues": ["extraction failed"], "needs_review": True}, str(e)[:200]
                row = {"file": t["file"], "layout": t["layout"],
                       "needs_review": pred.get("needs_review", True), "issues": "; ".join(pred.get("issues", [])),
                       "seconds": round(time.time() - start, 2), "error": err}
                for fld in FIELDS:
                    row[f"pred_{fld}"] = pred.get(fld)
                    row[f"ok_{fld}"] = int(same(fld, pred.get(fld), t[fld]))
                status = "OK " if all(row[f"ok_{fld}"] for fld in FIELDS) else "ERR"
                print(f"[{i}/{len(truth)}] {status} {t['file']} ({t['layout']}) {row['seconds']}s")
            row = {k: str(v) for k, v in row.items()}
            writer.writerow(row)
            f.flush()
            rows.append(row)

    secs = [float(r["seconds"]) for r in rows]
    metrics = {
        "backend": args.backend,
        "model": args.model if args.backend == "ollama" else "regex rules",
        "all_layouts": score(rows),
        "seen_layouts": score([r for r in rows if not r["layout"].startswith("holdout")]),
        "held_out_layouts": score([r for r in rows if r["layout"].startswith("holdout")]),
        "per_layout_all_fields_correct": {
            lay: score([r for r in rows if r["layout"] == lay])["all_fields_correct"]
            for lay in sorted({r["layout"] for r in rows})},
        "failed_calls": sum(bool(r["error"]) for r in rows),
        "seconds_per_invoice_mean": round(sum(secs) / len(secs), 2),
        "assumed_manual_minutes_per_invoice": args.manual_minutes,
        "manual_hours": round(len(rows) * args.manual_minutes / 60, 1),
        "automated_hours": round(sum(secs) / 3600, 2),
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    a = metrics["all_layouts"]
    print(f"\n{args.backend}: {a['mean_field_accuracy']:.1%} of fields correct, "
          f"{a['all_fields_correct']:.1%} of invoices fully correct, "
          f"{a['flagged_for_review']:.1%} flagged for review, {a['silent_errors']} silent errors")
    print(f"Held-out layouts: {metrics['held_out_layouts'].get('mean_field_accuracy', 0):.1%} of fields correct")
    print(f"Saved {out_dir / 'metrics.json'}")
    draw_chart()


if __name__ == "__main__":
    main()
