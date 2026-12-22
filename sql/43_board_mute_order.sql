-- 같은 시각에 저장된 글도 차단 전후를 구별한다. 기존 차단은 종전 시간 기준을 유지한다.
ALTER TABLE board_mute ADD COLUMN last_post_id bigint, ADD COLUMN last_comment_id bigint;
CREATE FUNCTION board_visible(p_viewer uuid, p_author uuid, p_post bigint,
                             p_created timestamptz, p_status text, p_comment bigint)
RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT p_status = 'PUBLISHED'
    AND NOT is_blocked_between(p_viewer, p_author)
    AND NOT EXISTS (
      SELECT 1 FROM board_mute m
       WHERE m.muter_id = p_viewer AND m.muted_id = p_author
         AND (m.source_post_id = p_post OR
             CASE WHEN m.last_post_id IS NULL THEN p_created >= m.created_at
                  WHEN p_comment IS NULL THEN p_post > m.last_post_id
                  ELSE p_comment > m.last_comment_id END))
$$;
