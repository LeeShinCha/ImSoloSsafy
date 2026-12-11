"""T4-07 게시판 신고 대상: 작성자는 서버가 찾아 report.target_user_id 에만 넣는다(응답 금지).
CRITICAL 신고는 운영자 검토 전까지 임시 숨김(HIDDEN)."""

from common.reports import Target
from board.models import Comment, Post
from board.services import visible_comments, visible_posts


def _post(reporter, target_id):
    p = visible_posts(reporter).filter(id=int(target_id)).first()
    if p is None:
        return None
    return Target(str(p.author_id), f"{p.title}\n{p.body}",
                  lambda: Post.objects.filter(id=p.id, status="PUBLISHED").update(status="HIDDEN"))


def _comment(reporter, target_id):
    c = visible_comments(reporter).filter(id=int(target_id)).first()
    if c is None:
        return None
    return Target(str(c.author_id), c.body,
                  lambda: Comment.objects.filter(id=c.id, status="PUBLISHED").update(status="HIDDEN"))


RESOLVERS = {"POST": _post, "COMMENT": _comment}
