INSERT INTO request_queue (user_id, task_type, status, run_at, dedup_key, max_attempts)
VALUES (?, 'SEND_MESSAGE', 'PENDING', CURRENT_TIMESTAMP, ?, ?)
