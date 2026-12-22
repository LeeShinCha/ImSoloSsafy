"""demo-cases/dist 를 다시 만든다.

    python demo-cases/build.py

지금 커밋(HEAD)의 앱 코드를 임시 git 작업 폴더에서 묶으므로 app/demo 는 건드리지 않는다.
커밋하지 않은 앱 수정은 들어가지 않는다.
필요한 것: git, Node(npm).
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = HERE / "dist"


def run(*cmd: str, cwd: Path) -> None:
    exe = shutil.which(cmd[0])
    if not exe:
        sys.exit(f"{cmd[0]} 를 찾지 못했어요.")
    subprocess.run([exe, *cmd[1:]], cwd=cwd, check=True)


def main() -> None:
    temp = Path(tempfile.mkdtemp(prefix="dw-"))
    work = temp / "w"
    out = temp / "dist"
    run("git", "worktree", "add", "--detach", str(work), "HEAD", cwd=ROOT)
    try:
        # 설정 파일은 아직 커밋 전이어도 되도록 지금 것을 옮겨 쓴다
        (work / "demo-cases").mkdir(exist_ok=True)
        for name in ("vite.config.mjs", "alert.js"):
            shutil.copy(HERE / name, work / "demo-cases" / name)
        demo = work / "app" / "demo"
        run("npm", "ci", cwd=demo)
        run("npx", "vite", "build", "--config", "../../demo-cases/vite.config.mjs", "--outDir", str(out),
            "--emptyOutDir", cwd=demo)
        if not (out / "app.js").is_file():
            sys.exit("묶은 결과에 app.js 가 없어요.")
        shutil.rmtree(DIST, ignore_errors=True)
        shutil.copytree(out, DIST)
    finally:
        # 여기서 만든 임시 작업 폴더만 지운다
        subprocess.run(["git", "worktree", "remove", "--force", str(work)], cwd=ROOT, check=False)
        shutil.rmtree(temp, ignore_errors=True)
    print(f"완료: {DIST}")


if __name__ == "__main__":
    main()
