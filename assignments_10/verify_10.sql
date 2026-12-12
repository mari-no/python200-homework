
##### Query 1: Dates with no enrichment

SELECT
    wr.date
FROM weather_raw AS wr
LEFT JOIN weather_enriched AS we
    ON wr.date = we.date
WHERE we.date IS NULL
ORDER BY wr.date;


##### Query 2: Good vs. not good

SELECT
    good_for_running,
    COUNT(*) AS day_count
FROM weather_enriched
GROUP BY good_for_running;
-- Before transform (expected, not actually measured):
-- Expected unmatched rows: 366
-- First date: 2023-01-01
-- Last date: 2026-11-24

-- After transform:
-- Unmatched rows: 0

-- Query 1 returned 0 rows after the transform instead of
-- 366 expected unmatched rows before it. This shows that
-- all raw records were enriched successfully.
--
-- Query 2 matches the Python result: 101 good days and
-- 265 days that were not good for running.