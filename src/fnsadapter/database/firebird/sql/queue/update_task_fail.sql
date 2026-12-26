UPDATE request_queue
SET status = 'FAILED',
    last_error = ?
WHERE id = ?
