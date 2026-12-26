SELECT CASE
         WHEN next_allowed_at > CURRENT_TIMESTAMP
         THEN DATEDIFF(MILLISECOND FROM CURRENT_TIMESTAMP TO next_allowed_at)
         ELSE 0
       END AS rate_limit
  FROM soap_rate_limit
 WHERE id = 1
 WITH LOCK
