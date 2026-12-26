INSERT INTO users (
    full_name,
    requested_inn,
    phone,
    connection_status
)
VALUES (?, ?, ?, 'PENDING')
RETURNING id
