#!/usr/bin/env python3
"""PostToolUse hook: kb/briefs/*-brief.md 파일 형식을 검사한다.

Claude Code가 Write/Edit 직후 이 스크립트를 실행하고, 입력은 stdin의 JSON이다.
형식이 맞지 않으면 exit 2와 stderr 메시지로 Claude에게 수정을 요청한다.
브리프 파일이 아니면 아무 일도 하지 않고 exit 0으로 끝낸다.
"""

import json
import pathlib
import sys

REQUIRED_FIELDS = ["**연구 질문**", "**방법**", "**결과**", "**한계**", "**내 연구와의 연결**"]
NO_PAPER_TEXT = "이번 주 관련 논문 없음"


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0

    file_path = (event.get("tool_input") or {}).get("file_path", "")
    if not file_path:
        return 0
    path = pathlib.Path(file_path)
    if not (path.name.endswith("-brief.md") and "briefs" in path.parts):
        return 0
    if not path.exists():
        return 0

    text = path.read_text(encoding="utf-8")
    problems = []

    if not text.startswith("# 주간 논문 브리프"):
        problems.append("첫 줄이 '# 주간 논문 브리프 YYYY-MM-DD' 제목이 아닙니다.")

    if "## 제외한 논문" not in text:
        problems.append("'## 제외한 논문' 섹션이 없습니다.")

    # 논문 항목은 '### '로 시작한다. 제외 섹션 이전 부분만 검사한다.
    body = text.split("## 제외한 논문")[0]
    entries = [block for block in body.split("\n### ")[1:]]

    if not entries and NO_PAPER_TEXT not in body:
        problems.append("논문 항목('### 제목')이 없고, '이번 주 관련 논문 없음' 표기도 없습니다.")

    for i, block in enumerate(entries, start=1):
        title = block.splitlines()[0][:60] if block else "(제목 없음)"
        if "](https://arxiv.org/abs/" not in block.splitlines()[0]:
            problems.append(f"항목 {i} '{title}': 제목 줄에 arXiv 링크가 없습니다.")
        missing = [f for f in REQUIRED_FIELDS if f not in block]
        if missing:
            problems.append(f"항목 {i} '{title}': 다음 항목이 없습니다 -> {', '.join(missing)}")

    if problems:
        msg = "브리프 형식 검사 실패. 아래를 고쳐서 같은 파일을 다시 저장하세요:\n- " + "\n- ".join(problems)
        sys.stderr.write(msg + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
