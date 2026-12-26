UPDATE request_queue
SET task_type = 'GET_MESSAGE',
    fns_message_id = ?
WHERE user_id = ?
  AND task_type = 'SEND_MESSAGE'
  AND status = 'RUNNING'
