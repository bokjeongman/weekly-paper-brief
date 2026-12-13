#!/usr/bin/env python3
"""arXiv 검색 MCP 서버 (stdio, 표준 라이브러리만 사용).

도구 1개: search_arxiv
  - query: arXiv 검색식 (예: ti:"non-line-of-sight", all:"single photon lidar")
  - days: 최근 며칠 안에 제출된 논문만 (기본 14)
  - max_results: 최대 개수 (기본 10, 최대 50)

프로토콜: JSON-RPC 2.0, 한 줄에 메시지 하나 (MCP stdio 전송 방식).
"""

import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_arxiv import build_query  # noqa: E402  (같은 폴더의 수집 모듈 재사용)

API = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
PROTOCOL_VERSION = "2024-11-05"

TOOL = {
    "name": "search_arxiv",
    "description": (
        "arXiv에서 최근 논문을 검색한다. query는 arXiv 검색식이다. "
        "제목 검색은 ti:\"...\", 초록은 abs:\"...\", 전체는 all:\"...\"를 쓴다. "
        "하이픈이 있는 용어는 ti:를 쓰는 것이 정확하다."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "arXiv 검색식"},
            "days": {"type": "integer", "description": "최근 며칠 (기본 14)", "default": 14},
            "max_results": {"type": "integer", "description": "최대 개수 (기본 10, 최대 50)", "default": 10},
        },
        "required": ["query"],
    },
}


_last_call = 0.0  # 마지막 arXiv 요청 시각 (초). arXiv API 규칙: 요청 사이 3초 이상.


def search_arxiv(query: str, days: int = 14, max_results: int = 10) -> list[dict]:
    global _last_call
    wait = 3.0 - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()

    end = dt.date.today()
    start = end - dt.timedelta(days=max(1, min(days, 365)))
    params = {
        "search_query": build_query(query, start, end),
        "start": 0,
        "max_results": max(1, min(max_results, 50)),
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    url = f"{API}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "paper-brief-mcp/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        root = ET.fromstring(resp.read())

    out = []
    for entry in root.findall(f"{ATOM}entry"):
        arxiv_id = entry.findtext(f"{ATOM}id", "").rsplit("/", 1)[-1]
        out.append({
            "title": " ".join(entry.findtext(f"{ATOM}title", "").split()),
            "url": f"https://arxiv.org/abs/{arxiv_id}",
            "published": entry.findtext(f"{ATOM}published", "")[:10],
            "abstract": " ".join(entry.findtext(f"{ATOM}summary", "").split()),
        })
    return out


def reply(msg_id, result=None, error=None) -> None:
    body = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        body["error"] = error
    else:
        body["result"] = result
    sys.stdout.write(json.dumps(body, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(msg: dict) -> None:
    method = msg.get("method")
    msg_id = msg.get("id")

    # 알림(id 없음)에는 응답하지 않는다.
    if msg_id is None:
        return

    if method == "initialize":
        reply(msg_id, {
            "protocolVersion": msg.get("params", {}).get("protocolVersion", PROTOCOL_VERSION),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "arxiv-search", "version": "0.1.0"},
        })
    elif method == "tools/list":
        reply(msg_id, {"tools": [TOOL]})
    elif method == "tools/call":
        params = msg.get("params", {})
        if params.get("name") != "search_arxiv":
            reply(msg_id, error={"code": -32602, "message": "unknown tool"})
            return
        args = params.get("arguments", {})
        try:
            papers = search_arxiv(
                args["query"],
                int(args.get("days", 14)),
                int(args.get("max_results", 10)),
            )
            text = json.dumps(papers, ensure_ascii=False, indent=2) if papers else "검색 결과 없음"
            reply(msg_id, {"content": [{"type": "text", "text": text}], "isError": False})
        except Exception as exc:  # 네트워크·검색식 오류를 도구 결과로 돌려준다
            reply(msg_id, {"content": [{"type": "text", "text": f"검색 실패: {exc}"}], "isError": True})
    elif method == "ping":
        reply(msg_id, {})
    else:
        reply(msg_id, error={"code": -32601, "message": f"method not found: {method}"})


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            handle(json.loads(line))
        except json.JSONDecodeError:
            continue


if __name__ == "__main__":
    main()
