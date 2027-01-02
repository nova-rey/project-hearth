-- Preserve existing payloads and backfill only provenance supported by recorded history.
UPDATE events AS ev SET event = ev.event || jsonb_build_object(
    'event_id', ev.run_id || '#' || ev.sequence::text,
    'run_id', ev.run_id,
    'sequence', ev.sequence,
    'previous_event_id', CASE WHEN EXISTS (
        SELECT 1 FROM events AS previous
        WHERE previous.run_id = ev.run_id AND previous.sequence = ev.sequence - 1
    ) THEN ev.run_id || '#' || (ev.sequence - 1)::text ELSE NULL END,
    'caused_by_event_id', (
        SELECT start_event.run_id || '#' || start_event.sequence::text
        FROM events AS start_event
        WHERE start_event.run_id = ev.run_id
          AND start_event.sequence < ev.sequence
          AND ev.event->>'type' IN ('work_completed', 'work_cancelled')
          AND start_event.event->>'type' = 'work_started'
          AND start_event.event->>'job_id' = ev.event->>'job_id'
        ORDER BY start_event.sequence DESC LIMIT 1
    ),
    'causation', CASE
        WHEN ev.event ? 'clock_step_id' THEN jsonb_build_object('type', 'clock_step', 'id', ev.event->>'clock_step_id')
        WHEN ev.event ? 'command_id' THEN jsonb_build_object('type', 'command', 'id', ev.event->>'command_id')
        WHEN ev.event ? 'job_id' THEN jsonb_build_object('type', 'work_job', 'id', ev.event->>'job_id')
        ELSE jsonb_build_object('type', 'operator', 'id', NULL)
    END,
    'correlation_id', COALESCE(ev.event->>'job_id', ev.event->>'command_id', ev.event->>'clock_step_id')
);
INSERT INTO schema_migrations(version) VALUES (7);
