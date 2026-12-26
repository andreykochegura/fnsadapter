UPDATE request_queue
SET task_type = ?,
    fns_message_id = ?,
    status = 'PENDING',
    run_at = DATEADD(SECOND, ?, CURRENT_TIMESTAMP),
    locked_by = NULL,
    locked_until = NULL
WHERE id = ?
