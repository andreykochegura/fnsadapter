UPDATE users
SET connection_status = 'FAILED',
    last_error = ?
WHERE id = ?
