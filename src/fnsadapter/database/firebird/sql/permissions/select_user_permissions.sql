SELECT p.code
FROM user_partner_permissions upp
JOIN partner_permissions p ON p.id = upp.permission_id
WHERE upp.user_id = ?
ORDER BY p.code
