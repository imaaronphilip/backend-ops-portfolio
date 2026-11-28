-- Denominator: unique persisted recordings, including those awaiting review.
SELECT site_id, COUNT(*) AS unique_recordings,
       SUM(CASE WHEN status='accepted' THEN 1 ELSE 0 END) AS accepted,
       SUM(CASE WHEN status='review' THEN 1 ELSE 0 END) AS awaiting_review,
       ROUND(SUM(CASE WHEN status='accepted' THEN duration_s ELSE 0 END)/3600.0, 3) AS accepted_hours
FROM recordings GROUP BY site_id ORDER BY site_id;

-- Ingestion outcomes for one file attempt. Bind :run_id.
SELECT outcome, COUNT(*) AS rows FROM row_results
WHERE run_id=:run_id GROUP BY outcome;

-- Quarantine records, including the original input and the reason.
SELECT run_id, line_number, recording_id, reasons_json, raw_json
FROM row_results WHERE outcome='rejected' ORDER BY id;
