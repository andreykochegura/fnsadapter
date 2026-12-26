INSERT INTO soap_log (
    direction,
    method_name,
    payload,
    related_user_id,
    related_message_id,
    http_status,
    soap_status,
    error_text,
    correlation_id,
    endpoint,
    duration_ms,
    attempt_no
)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
