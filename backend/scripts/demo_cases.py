"""시시비비 화면이 든 체험: demo.py 를 그대로 쓰고 앱 화면만 demo-cases/dist 로 바꾼다. demo-cases/README.md 참고.

    python scripts/demo_cases.py            가짜 AI (비용 없음)
    python scripts/demo_cases.py --live     실제 Claude Haiku (ANTHROPIC_API_KEY 필요, 사연 1건에 약 $0.01)
나머지 옵션(--reset, --port, --no-browser)은 demo.py 와 같다.
"""

import argparse
import os
import sys

import demo

LIVE_MODEL = "claude-haiku-5-5"  # 비용 때문에 실제 호출은 Haiku 만 쓴다
KEY = "ANTHROPIC_API_KEY"


def user_env(name: str) -> str:
    """Windows 사용자 환경 변수. 창을 연 뒤에 등록한 값은 이 프로세스에 없어서 직접 읽는다."""
    if sys.platform != "win32":
        return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, kind = winreg.QueryValueEx(key, name)
    except OSError:
        return ""
    return winreg.ExpandEnvironmentStrings(value) if kind == winreg.REG_EXPAND_SZ else str(value)


def apply_ai_env(live: bool) -> None:
    """demo.py 와 Django 는 backend/.env 를 overwrite=False 로 읽으므로 여기서 정한 값이 이기고, 워커도 물려받는다."""
    if not live:
        os.environ["LLM_BACKEND"] = "fake"
        return
    api_key = (os.environ.get(KEY) or user_env(KEY)).strip()
    if not api_key:
        sys.exit(f"--live 를 쓰려면 {KEY} 환경 변수가 필요해요. 등록한 뒤 다시 실행해 주세요.")
    os.environ.update({KEY: api_key, "LLM_BACKEND": "claude", "LLM_MODEL": LIVE_MODEL})


def main() -> None:
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--live", action="store_true")
    args, rest = parser.parse_known_args()
    if "-h" in rest or "--help" in rest:
        print("--live  실제 Claude Haiku 를 쓴다 (없으면 가짜 AI)")
    else:
        apply_ai_env(args.live)
        ai = "실제 Claude Haiku 예요 (사연 1건에 약 $0.01)." if args.live else "가짜 응답이에요 (비용 없음)."
        print(f"AI: {ai}", flush=True)
    # AI 단계는 같이 뜨는 워커가 처리한다. 개발 기본값(commit)이면 판정이 끝날 때까지 답변 화면이 40초 넘게 멈춘다
    os.environ.setdefault("JOBS_EAGER", "off")
    os.environ.setdefault("JOB_POLL_INTERVAL_SECONDS", "0.5")
    demo.WEB = demo.BACKEND.parent / "demo-cases" / "dist"
    if not (demo.WEB / "app.js").is_file():
        sys.exit("demo-cases/dist 가 없어요. demo-cases/README.md 를 보고 만들어 주세요.")
    sys.argv = [sys.argv[0], *rest]
    demo.main()


if __name__ == "__main__":
    main()
