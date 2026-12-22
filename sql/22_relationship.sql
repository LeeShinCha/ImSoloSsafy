CREATE TABLE relationship_choice (
    user_id uuid PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
    status varchar(8) NOT NULL CHECK (status IN ('SOLO', 'COUPLE', 'LATER'))
);
