#!/usr/bin/env python3
"""arXiv 공개 API로 관심 분야 최근 논문을 수집해 JSON과 마크다운으로 저장한다.

사용법:
    python3 scripts/fetch_arxiv.py                # 최근 7일, 분야별 최대 10편
    python3 scripts/fetch_arxiv.py --days 14 --max 20

요약은 하지 않는다. 요약은 skills/paper-brief 스킬이 담당한다.
arXiv API 이용 규칙에 따라 요청 사이에 3초를 쉰다.
"""

import argparse
import datetime as dt
import json
import pathlib
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

API = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
USER_AGENT = "paper-brief-script/0.1 (personal research digest)"

# 분야 이름 -> arXiv 검색식. 필요하면 여기에 분야를 추가한다.
TOPICS = {
    # 제목 검색만 쓴다. all:/abs:에서는 하이픈 구문이 엉뚱하게 매칭되고,
    # "NLOS" 단독 검색은 물리학의 "NLO"와 섞인다.
    "NLOS imaging": 'ti:"non-line-of-sight"',
    "Single-photon LiDAR": 'all:"single-photon lidar" OR all:"single photon lidar"',
    "3D reconstruction": 'all:"3D reconstruction" OR all:"point cloud completion"',
    "3D vision": 'cat:cs.CV AND all:"3D"',
    "LLM": 'all:"large language model"',
}

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "kb" / "briefs"


def build_query(search: str, start: dt.date, end: dt.date) -> str:
    """검색식에 제출일 범위를 붙인다. arXiv 날짜 형식은 YYYYMMDDHHMM."""
    date_range = f"submittedDate:[{start:%Y%m%d}0000 TO {end:%Y%m%d}2359]"
    return f"({search}) AND {date_range}"


def fetch(search: str, start: dt.date, end: dt.date, max_results: int) -> list[dict]:
    params = {
        "search_query": build_query(search, start, end),
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    url = f"{API}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        root = ET.fromstring(resp.read())

    papers = []
    for entry in root.findall(f"{ATOM}entry"):
        arxiv_id = entry.findtext(f"{ATOM}id", "").rsplit("/", 1)[-1]
        papers.append({
            "id": arxiv_id,
            "title": " ".join(entry.findtext(f"{ATOM}title", "").split()),
            "authors": [a.findtext(f"{ATOM}name", "") for a in entry.findall(f"{ATOM}author")],
            "published": entry.findtext(f"{ATOM}published", ""),
            "abstract": " ".join(entry.findtext(f"{ATOM}summary", "").split()),
            "url": f"https://arxiv.org/abs/{arxiv_id}",
        })
    return papers


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7, help="최근 며칠 치를 가져올지")
    parser.add_argument("--max", type=int, default=10, help="분야별 최대 논문 수")
    args = parser.parse_args()

    end = dt.date.today()
    start = end - dt.timedelta(days=args.days)

    results = {}
    for i, (topic, search) in enumerate(TOPICS.items()):
        if i > 0:
            time.sleep(3)  # arXiv API 요청 간격 규칙
        results[topic] = fetch(search, start, end, args.max)
        print(f"{topic}: {len(results[topic])}편")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = end.isoformat()
    (OUT_DIR / f"{stamp}-raw.json").write_text(
        json.dumps({"range": [start.isoformat(), end.isoformat()], "topics": results},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [f"# 수집 결과 {start} ~ {end}", ""]
    for topic, papers in results.items():
        lines.append(f"## {topic} ({len(papers)}편)")
        for p in papers:
            lines.append(f"- [{p['title']}]({p['url']}) — {p['published'][:10]}")
        lines.append("")
    (OUT_DIR / f"{stamp}-raw.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"저장: {OUT_DIR / (stamp + '-raw.json')}")


if __name__ == "__main__":
    main()
