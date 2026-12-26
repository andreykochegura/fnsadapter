UPDATE request_queue
SET status = 'PENDING',
    run_at = DATEADD(SECOND, ?, CURRENT_TIMESTAMP),
    last_error = ?,
    attempt_count = attempt_count + 1,
    locked_by = NULL,
    locked_until = NULL
WHERE id = ?
