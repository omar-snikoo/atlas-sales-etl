-- Read these queries after loading the snapshot with python atlas.py.
-- All sums use integer centimes. The final division only formats results.
SELECT city, SUM(invoices) AS invoices, SUM(units) AS units,
       ROUND(SUM(revenue_cents) / 100.0, 2) AS revenue_mad
FROM daily_sales
GROUP BY city
ORDER BY SUM(revenue_cents) DESC, city;

WITH d AS (
    SELECT day, SUM(revenue_cents) AS cents
    FROM daily_sales GROUP BY day
)
SELECT day, ROUND(cents / 100.0, 2) AS daily_mad,
       ROUND(SUM(cents) OVER (ORDER BY day) / 100.0, 2) AS cumulative_mad
FROM d ORDER BY day;

SELECT reason, COUNT(*) AS affected_rows
FROM rejects GROUP BY reason ORDER BY affected_rows DESC, reason;
