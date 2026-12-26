SELECT id,
       COALESCE(fns_inn, requested_inn),
       full_name,
       phone,
       connection_status
  FROM users
 WHERE requested_inn = ?
    OR fns_inn = ?
 ORDER BY CASE WHEN fns_inn = ? THEN 0 ELSE 1 END
  ROWS 1
