UPDATE request_queue
SET status = 'RUNNING',
    locked_by = ?,
    locked_until = DATEADD(SECOND, ?, CURRENT_TIMESTAMP)
WHERE id = ?
