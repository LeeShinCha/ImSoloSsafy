CREATE TABLE daily_balance_comment_recommend (
    comment_id bigint NOT NULL REFERENCES daily_balance_comment(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    PRIMARY KEY (comment_id, user_id)
);
CREATE INDEX daily_balance_comment_recommend_user_idx ON daily_balance_comment_recommend (user_id);
