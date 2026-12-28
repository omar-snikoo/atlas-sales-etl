# Atlas Sales ETL

Load an imperfect sales export into SQLite, inspect rejected records and report daily sales in Moroccan dirhams. The included example has twelve fictional invoice rows across five cities.

## Run locally

Python 3.10+ and its standard library are enough.

```sh
python atlas.py
python -m unittest -v
```

| Input rows | Accepted invoices | Rejected rows | Duplicates skipped | Revenue |
| --- | --- | --- | --- | --- |
| 12 | 7 | 4 | 1 | 1,222.99 MAD |

## Follow an invoice

In [sales.csv](sales.csv), AT-004 occurs twice with different capitalization and price formatting. Both records normalize to the same invoice, so it contributes **80.00 MAD** once. AT-008 has two different quantities. Both versions go to the rejection file, where a reviewer can see the conflict.

## Input contract

```csv
invoice_id,day,city,units,unit_price_mad
AT-001,2026-01-05,Casablanca,2,89.50
```

Each file is a full snapshot with one row per invoice. Use UTF-8, the exact column order above and ISO dates. Unit counts must be positive integers up to 10,000. Prices allow up to seven digits before the decimal separator and two after it. Quote comma prices like `"39,50"`. Monetary totals use integer centimes.

```sh
python atlas.py private/invoices.csv --output output/january
```

## Outputs

| File | Contents |
| --- | --- |
| `atlas.sqlite3` | Clean invoices, rejected rows and the daily sales view |
| `daily_sales.csv` | Counts, units and revenue by day and city |
| `rejected.csv` | Source line, reason and original row encoded as JSON |
| `summary.json` | Reconciliation counts and total revenue |

Run [analysis.sql](analysis.sql) against the generated database to inspect city totals, cumulative revenue and rejection reasons. If the SQLite shell is installed, open it with `sqlite3 output/atlas.sqlite3` and enter `.read analysis.sql`.

## Reliability

A successful run replaces the previous snapshot in the selected output directory. Replaying a file does not double-count sales. Input validation happens first. A malformed header or an empty set of valid invoices stops the run. SQLite rolls back a failed refresh.

Exports are replaced individually after the database commit. If exporting fails, fix the output location and rerun the snapshot. Keep private exports outside version control because rejected rows contain original input values.

The example runs in memory before loading SQLite. For large snapshots, a useful extension is a staging table that groups conflicting invoices without retaining the entire file in Python.

[MIT license](LICENSE)
