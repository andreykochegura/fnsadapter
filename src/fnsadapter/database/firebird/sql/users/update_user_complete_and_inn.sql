UPDATE users
SET fns_inn = ?,
    connection_status = 'COMPLETED',
    last_error = NULL
WHERE id = ?
