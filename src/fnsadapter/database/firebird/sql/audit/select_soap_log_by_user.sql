SELECT a.created_at, a.direction, a.method_name, a.related_message_id,
       a.http_status, a.soap_status, a.error_text, a.payload,
       a.correlation_id, a.endpoint, a.duration_ms, a.attempt_no
  FROM soap_log a
  JOIN users u ON u.id = a.related_user_id
 WHERE u.requested_inn = ?
    OR u.fns_inn = ?
 ORDER BY a.created_at, a.id
