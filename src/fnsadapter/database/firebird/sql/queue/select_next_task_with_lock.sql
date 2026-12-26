SELECT FIRST 1
    id,
    user_id,
    task_type,
    attempt_count,
    max_attempts,
    fns_message_id
FROM request_queue
WHERE
    (status = 'PENDING' AND run_at <= CURRENT_TIMESTAMP)
    OR
    (status = 'RUNNING' AND locked_until < CURRENT_TIMESTAMP)
ORDER BY run_at, id
WITH LOCK SKIP LOCKED
