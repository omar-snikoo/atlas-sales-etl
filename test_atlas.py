import sqlite3
import tempfile
import unittest
from pathlib import Path
from atlas import HEADER, normalize, refresh, run


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.space = tempfile.TemporaryDirectory()
        self.addCleanup(self.space.cleanup)
        self.folder = Path(self.space.name)
        self.source = Path(__file__).with_name("sales.csv")

    def test_repeated_snapshot(self):
        summary = run(self.source, self.folder)
        self.assertEqual(summary, {"rows": 12, "accepted": 7, "rejected": 4,
                                   "duplicates": 1, "revenue_mad": "1222.99"})
        self.assertEqual(run(self.source, self.folder), summary)
        db = sqlite3.connect(self.folder / "atlas.sqlite3")
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM invoices").fetchone()[0], 7)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM invoices WHERE invoice_id='AT-008'").fetchone()[0], 0)
        db.executescript(Path(__file__).with_name("analysis.sql").read_text(encoding="utf-8"))

    def test_bad_snapshot_preserves_previous_data(self):
        run(self.source, self.folder)
        old = (self.folder / "daily_sales.csv").read_bytes()
        for contents in ("invalid header", ",".join(HEADER) + "\nwrong\n"):
            bad = self.folder / "bad.csv"
            bad.write_text(contents, encoding="utf-8")
            with self.assertRaises(ValueError):
                run(bad, self.folder)
            self.assertEqual((self.folder / "daily_sales.csv").read_bytes(), old)

    def test_sql_rollback(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        a = ("X", "2026-01-01", "Fes", 1, 25)
        b = ("Y", "2026-02-01", "Rabat", 10, 12)
        refresh(db, [a], [])
        with self.assertRaises(sqlite3.IntegrityError):
            refresh(db, [b,b], [])
        self.assertEqual(db.execute("SELECT * FROM invoices").fetchall(), [a])

    def test_decimal_prices(self):
        row = ["a-1", "2026-01-06", " FES ", "3", "0,10"]
        self.assertEqual(normalize(row), ("A-1", "2026-01-06", "Fes", 3, 10))
        for bad in ("-3", "NaN", "12.333", "1e3"):
            with self.assertRaises(ValueError):
                normalize([*row[:-1], bad])

    def test_invalid_city(self):
        with self.assertRaises(ValueError):
            normalize(["A", "2026-01-05", "=formula", "1", "1"])


if __name__ == "__main__":
    unittest.main()
