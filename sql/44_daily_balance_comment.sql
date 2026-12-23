CREATE TABLE daily_balance_comment (
    id bigserial PRIMARY KEY,
    game_day date NOT NULL,
    user_id uuid NOT NULL,
    body varchar(1000) NOT NULL CHECK (length(btrim(body)) > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (game_day, user_id) REFERENCES daily_balance_vote (game_day, user_id) ON DELETE CASCADE
);
CREATE INDEX daily_balance_comment_day_idx ON daily_balance_comment (game_day, id DESC);
CREATE INDEX daily_balance_comment_user_rate_idx ON daily_balance_comment (user_id, created_at DESC);
