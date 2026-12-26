INSERT INTO partner_permissions (code) VALUES ('INCOME_REGISTRATION');

CREATE TABLE soap_rate_limit (
    id SMALLINT NOT NULL PRIMARY KEY,
    next_allowed_at TIMESTAMP WITH TIME ZONE NOT NULL
);

INSERT INTO soap_rate_limit (id, next_allowed_at)
VALUES (1, CURRENT_TIMESTAMP);

GRANT SELECT, UPDATE ON soap_rate_limit TO ROLE app_role;

COMMIT;
