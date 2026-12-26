UPDATE soap_rate_limit
   SET next_allowed_at = DATEADD(
       MILLISECOND, ?,
       IIF(next_allowed_at > CURRENT_TIMESTAMP, next_allowed_at, CURRENT_TIMESTAMP)
   )
 WHERE id = 1
