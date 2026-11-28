-- One row per site. Keep sites with no bookings using a LEFT JOIN.
SELECT s.id, s.name, COUNT(d.id) AS bookings,
       SUM(CASE WHEN d.status = 'checked_out' THEN 1 ELSE 0 END) AS in_field
FROM sites s LEFT JOIN deployments d ON d.site_id = s.id
GROUP BY s.id, s.name ORDER BY s.id;

-- Overdue equipment. Bind :as_of to a normalized UTC timestamp.
SELECT id, equipment_id, operator, end_at
FROM deployments WHERE status = 'checked_out' AND end_at < :as_of
ORDER BY end_at;

-- Ordered history for a single deployment; bind :deployment_id.
SELECT action, actor, at FROM audit_events
WHERE deployment_id = :deployment_id ORDER BY id;
