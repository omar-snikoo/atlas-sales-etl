"""Turn an invoice snapshot into checked daily totals by city."""
import argparse
import csv
import json
import os
import re
import sqlite3
import tempfile
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

HEADER = ["invoice_id", "day", "city", "units", "unit_price_mad"]
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS invoices (
        invoice_id TEXT PRIMARY KEY, day TEXT NOT NULL, city TEXT NOT NULL,
        units INTEGER CHECK(units>0), cents INTEGER CHECK(cents>=0))""",
    """CREATE TABLE IF NOT EXISTS rejects (
        line_no INTEGER PRIMARY KEY, reason TEXT NOT NULL, original TEXT NOT NULL)""",
    """CREATE VIEW IF NOT EXISTS daily_sales AS
        SELECT day, city, COUNT(*) AS invoices, SUM(units) AS units,
               SUM(units*cents) AS revenue_cents FROM invoices GROUP BY day, city""",
)


def normalize(row):
    if len(row) != len(HEADER):
        raise ValueError("wrong_column_count")
    invoice, day, city, units, price = (cell.strip() for cell in row)
    invoice = invoice.upper()
    city = " ".join(city.split()).title()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,39}", invoice):
        raise ValueError("invalid_invoice_id")
    if not city or len(city) > 80 or not city[0].isalpha() or not city.isprintable():
        raise ValueError("invalid_city")
    try:
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError()
    except ValueError as error:
        raise ValueError("invalid_date") from error
    if not re.fullmatch(r"[0-9]{1,6}", units) or not 0 < int(units) <= 10000:
        raise ValueError("invalid_units")
    if not re.fullmatch(r"[0-9]{1,7}([.,][0-9]{1,2})?", price):
        raise ValueError("invalid_price")
    cents = int(Decimal(price.replace(",", ".")) * 100)
    return invoice, day, city, int(units), cents


def extract(path):
    groups = defaultdict(list)
    rejects = []
    duplicates = 0
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        if next(reader, None) != HEADER:
            raise ValueError("Invalid CSV header. See sales.csv for the accepted column order.")
        for row in reader:
            raw = json.dumps(row, ensure_ascii=False)
            try:
                record = normalize(row)
            except ValueError as exc:
                rejects.append((reader.line_num, str(exc), raw))
                continue
            groups[record[0]].append((reader.line_num, record, raw))
    good = []
    for rows in groups.values():
        # Conflicting valid versions of one invoice are unsafe to aggregate.
        if len({record for _, record, _ in rows}) != 1:
            rejects.extend((line, "conflicting_invoice", raw) for line, _, raw in rows)
        else:
            good.append(rows[0][1])
            duplicates += len(rows) - 1
    if not good:
        raise ValueError("No valid invoices. Previous snapshot preserved.")
    return good, sorted(rejects), duplicates


def refresh(db, good, rejects):
    db.execute("BEGIN IMMEDIATE")
    with db:
        for statement in SCHEMA:
            db.execute(statement)
        db.execute("DELETE FROM invoices")
        db.execute("DELETE FROM rejects")
        db.executemany("INSERT INTO invoices VALUES(?,?,?,?,?)", good)
        db.executemany("INSERT INTO rejects VALUES(?,?,?)", rejects)
        daily = db.execute("SELECT * FROM daily_sales ORDER BY day,city").fetchall()
        if sum(row[4] for row in daily) != sum(r[3]*r[4] for r in good):
            raise ValueError("Totals disagree. Previous snapshot preserved.")
    return daily


def mad(cents):
    return f"{cents//100}.{cents%100:02d}"


def atomic_write(path, write):
    file = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", delete=False,
                                       dir=path.parent)
    try:
        with file:
            write(file)
        os.replace(file.name, path)
    finally:
        Path(file.name).unlink(missing_ok=True)


def run(source, folder):
    good, rejects, duplicates = extract(source)
    folder.mkdir(exist_ok=True, parents=True)
    for name in ("atlas.sqlite3", "daily_sales.csv", "rejected.csv", "summary.json"):
        if source.resolve() == (folder / name).resolve():
            raise ValueError("Input cannot be one of the output files.")
    db = sqlite3.connect(folder / "atlas.sqlite3")
    try:
        daily = refresh(db, good, rejects)
    finally:
        db.close()
    summary = {"rows": len(good)+len(rejects)+duplicates, "accepted": len(good),
               "rejected": len(rejects), "duplicates": duplicates,
               "revenue_mad": mad(sum(row[4] for row in daily))}

    def export_daily(file):
        writer = csv.writer(file)
        writer.writerow(["day", "city", "invoices", "units", "revenue_mad"])
        for day, city, count, units, cents in daily:
            writer.writerow([day, city, count, units, mad(cents)])

    def export_errors(file):
        writer = csv.writer(file)
        writer.writerow(["source_line", "reason", "original_json"])
        writer.writerows(rejects)

    atomic_write(folder / "daily_sales.csv", export_daily)
    atomic_write(folder / "rejected.csv", export_errors)
    atomic_write(folder / "summary.json", lambda f: json.dump(summary, f, indent=2))
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", nargs="?", type=Path, default=Path(__file__).with_name("sales.csv"))
    p.add_argument("--output", type=Path, default=Path("output"))
    args = p.parse_args()
    try:
        print(json.dumps(run(args.source, args.output), indent=2))
    except (csv.Error, ValueError, OSError, sqlite3.Error) as error:
        raise SystemExit(f"Atlas: {error}")
