INSERT INTO migrations (file_name, checksum, applied_by, status, execution_ms)
VALUES (?, ?, CURRENT_USER, 'applied', ?)
