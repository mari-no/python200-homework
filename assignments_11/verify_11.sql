
### Raw table summary

SELECT
    COUNT(*) AS total_rows,
    MAX(loaded_at) AS most_recent_loaded_at
FROM weather_raw;

-- Results:
-- total_rows: 366
-- most_recent_loaded_at: 2026-11-25 01:38:18.879213+00


### Enriched table summary

SELECT
    COUNT(*) AS total_rows,
    MAX(enriched_at) AS most_recent_enriched_at,
    ROUND(
        (
            SELECT COUNT(*)
            FROM weather_enriched
            WHERE good_for_running = true
        ) * 100.0 / COUNT(*),
        1
    ) AS good_running_percentage
FROM weather_enriched;
-- Results:
-- total_rows: 366
-- most_recent_enriched_at: 2026-12-09 00:41:08.98194+00
-- good_running_percentage: 27.6


### Analysis

-- 1. The weather_raw table contains 366 records.
--    The most recent loaded_at timestamp is November 25, 2026.
--
-- 2. The weather_enriched table contains 366 records.
--    The most recent enriched_at timestamp is December 9, 2026.
--
-- 3. 27.6% of the weather records are classified as good for running.
--
-- 4. The timestamps are different because the pipeline upserted
--    existing raw records without updating loaded_at, and the
--    transform task skipped records that were already enriched.