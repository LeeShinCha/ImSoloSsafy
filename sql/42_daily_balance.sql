CREATE TABLE daily_balance_vote (
    game_day date NOT NULL,
    user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    option_idx smallint NOT NULL CHECK (option_idx IN (1,2)),
    PRIMARY KEY (game_day, user_id)
);
