"""인증: 구현점 1의 JWT(core.auth · accounts.auth.UserAuth)를 그대로 쓴다.

구현점 2·3·4 코드와 테스트가 부르던 이름만 남겨 둔다. request.auth = AppUser.
"""

from accounts.auth import UserAuth as BearerAuth  # noqa: F401
from core.auth import issue_access_token as issue_token  # noqa: F401
