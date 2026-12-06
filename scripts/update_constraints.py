"""constraints.txt 재생성 — requirements.txt가 끌어오는 전이 의존성 버전을 Linux·Windows 공통으로 고정한다.

    uv 필요(`pip install uv`):  python scripts/update_constraints.py

requirements.txt에 직접 적힌 패키지는 넣지 않는다. 넣으면 dependabot이 requirements.txt 핀을 올리는
PR마다 constraints와 충돌해 설치가 실패한다. 전이 의존성은 dependabot이 올리지 않으므로 분기마다,
그리고 dependabot PR 설치가 constraints와 충돌할 때 다시 돌린다(.claude/rules/deploy.md).
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = """\
# requirements.txt의 전이 의존성 고정 — 직접 고치지 말고 `python scripts/update_constraints.py`로 재생성한다.
# 설치는 항상 `-c constraints.txt`와 함께(render.yaml·CI·dev.sh/dev.bat). requirements.txt에 적힌 패키지는 넣지 않는다.
"""
# 직접 의존성이 `==`로 정확히 정하는 패키지 — 고정해 봐야 그 의존성을 올릴 때마다 충돌만 난다.
LOCKSTEP = {"pydantic-core"}  # pydantic


def _name(line: str) -> str:
    return re.split(r"[\s\[=<>!~;]", line.strip(), maxsplit=1)[0].lower().replace("_", "-")


def direct_names() -> set[str]:
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    return {_name(line) for line in lines if line.strip() and not line.lstrip().startswith("#")}


def main() -> None:
    uv = shutil.which("uv")
    if uv is None:
        sys.exit("uv가 필요합니다:  pip install uv")
    python_version = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "compiled.txt"
        subprocess.run(
            [uv, "pip", "compile", "requirements.txt", "--universal", "--python-version", python_version,
             "--no-header", "--no-annotate", "-q", "-o", str(out)],
            cwd=ROOT,
            check=True,
        )
        compiled = out.read_text(encoding="utf-8").splitlines()
    direct = direct_names()
    pins = [line for line in compiled if line.strip() and _name(line) not in direct | LOCKSTEP]
    (ROOT / "constraints.txt").write_text(HEADER + "\n".join(pins) + "\n", encoding="utf-8")
    print(f"constraints.txt: {len(pins)} pins")


if __name__ == "__main__":
    main()
