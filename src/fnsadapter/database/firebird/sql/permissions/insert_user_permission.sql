INSERT INTO user_partner_permissions (user_id, permission_id)
SELECT ?, id
FROM partner_permissions
WHERE code = ?
