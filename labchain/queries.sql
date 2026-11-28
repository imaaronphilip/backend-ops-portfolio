-- One row per sample. Aggregate readings BEFORE joining event history to avoid
-- multiplying readings by the number of handoffs.
WITH observed AS (
    SELECT sample_id, COUNT(*) AS reading_count,
           MIN(temperature_c) AS min_c, MAX(temperature_c) AS max_c
    FROM readings GROUP BY sample_id
)
SELECT s.id, o.reading_count, o.min_c, o.max_c,
       (SELECT h.state FROM handoffs h WHERE h.sample_id=s.id
        ORDER BY h.sequence DESC LIMIT 1) AS latest_state
FROM samples s LEFT JOIN observed o ON o.sample_id=s.id ORDER BY s.id;

-- Excursion observations; no inference about unobserved time intervals.
SELECT r.reading_id, r.sample_id, r.recorded_at, r.temperature_c,
       s.lower_c, s.upper_c
FROM readings r JOIN samples s ON s.id=r.sample_id
WHERE r.temperature_c < s.lower_c OR r.temperature_c > s.upper_c
ORDER BY r.sample_id,r.recorded_at;
