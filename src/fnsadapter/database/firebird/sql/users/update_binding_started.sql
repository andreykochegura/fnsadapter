UPDATE users
SET fns_message_id = ?,
    connection_status = 'IN_PROGRESS'
WHERE id = ?
