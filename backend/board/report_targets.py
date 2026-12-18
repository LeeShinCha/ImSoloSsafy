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


def _unhide_post(target_id):
    """신고 기각·경고만·이의 인용: 임시 숨김(HIDDEN)만 되돌린다. 공개 검증은 이미 통과한 버전이다."""
    Post.objects.filter(id=int(target_id), status="HIDDEN").update(status="PUBLISHED")


def _unhide_comment(target_id):
    Comment.objects.filter(id=int(target_id), status="HIDDEN").update(status="PUBLISHED")


RESOLVERS = {"POST": _post, "COMMENT": _comment}
UNHIDE = {"POST": _unhide_post, "COMMENT": _unhide_comment}
