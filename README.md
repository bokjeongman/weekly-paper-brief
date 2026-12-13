# 주간 논문 브리프 (Weekly Paper Brief)

관심 분야의 최신 arXiv 논문을 매주 월요일 아침에 모아, 한국어로 요약하고 **내 연구와의 연결**을 한 줄로 판단해 주는 Claude Code 플러그인.

- 배포 형태: 플러그인
- 깃헙 링크: https://github.com/bokjeongman/weekly-paper-brief

---

## 1. 기획 의도

연구자는 3D Vision, Single-Photon LiDAR, NLOS imaging, 3D Reconstruction, LLM처럼 여러 분야의 새 논문을 매주 직접 찾아야 한다. 검색 알림은 키워드만 보기 때문에 "지금 내가 푸는 문제와 관련 있는지"는 결국 사람이 다시 읽고 판단한다.

이 플러그인은 **내 연구 문제와 이미 읽은 논문(시드)을 기준으로** 이번 주 논문을 고르고, 한국어로 한 줄씩 판단해 준다.

- 내 연구 문제: 단일 광자 LiDAR와 NLOS 이미징 데이터에서, 가려진 장면이나 약한 신호를 3D로 복원한다.

## 2. 풀려는 문제

| 항목 | 내용 |
|---|---|
| 대상 | 3D Vision·이미징 분야에서 매주 논문을 찾는 연구자 |
| 문제 | 여러 분야의 최신 논문을 찾고, 읽을 것을 고르고, 내 연구와 연결하는 데 매주 시간이 든다 |
| 원인 | ① 논문이 여러 분야에 흩어져 있다 ② 키워드 검색 알림은 내 연구 문제를 모른다 ③ 영어 초록을 하나씩 읽어야 관련성을 알 수 있다 |
| 해결책 | arXiv에서 최근 7일 논문을 자동 수집 → 관련 없는 논문은 이유와 함께 제외 → 연구 질문·방법·결과·한계를 한국어로 요약 → 시드 논문 기준으로 연결 강도(강함·중간·약함·없음) 표시 |

### 연결 판단 방식

새 논문을 시드 논문(`kb/seed/papers-seed.md`)과 세 축에서 비교한다.

| 축 | 질문 | 예 |
|---|---|---|
| 문제 | 같은 문제(복원, 완성, 신호 처리)를 푸는가? | NLOS 복원, 점군 완성 |
| 방법 | 같은 도구(unrolling, 확산 모델 사전 지식)를 쓰는가? | 확산 모델 사전 지식 |
| 센서·데이터 | 같은 센서(SPAD, 소비자 LiDAR)나 데이터셋을 쓰는가? | 저가 LiDAR 데이터셋 |

어느 축에도 해당하지 않으면 "직접 연결 없음"으로 적는다.

## 3. 작동 방식

```
[월 09:00 Windows 작업 스케줄러]
   ▼
① 수집   scripts/fetch_arxiv.py      arXiv API, 분야별 최근 7일
   ▼
② 선별·요약  Claude + 스킬 paper-brief   제외 사유 기록, 한국어 요약, 연결 판단
   ▼
③ 저장   kb/briefs/YYYY-MM-DD-brief.md
   ▼
④ 검사   hook → scripts/check_brief.py   형식이 틀리면 Claude가 고쳐 다시 저장
   ▼
⑤ 그래프  scripts/build_graph.py     시드 + 모든 브리프 → kb/graph.html
   ▼
⑥ 기록   kb/briefs/run-log.txt
```

| 구성요소 | 역할 |
|---|---|
| 스킬 `paper-brief` | 브리프의 형식과 쓰기 규칙 정의 |
| MCP `arxiv-search` | 대화 중 Claude가 arXiv를 직접 검색하는 도구 (요청 간격 3초) |
| hook `check_brief.py` | 브리프 저장 시 형식 검사 (제목, arXiv 링크, 필수 필드, 제외 섹션) |
| `build_graph.py` | 시드 논문과 주간 브리프를 옵시디언 그래프 뷰처럼 한 장의 HTML(`kb/graph.html`)로 만든다. 외부 라이브러리 없이 브라우저에서 바로 열린다 |
| 작업 스케줄러 | 매주 월요일 09:00 실행. PC가 꺼져 있었다면 켜질 때 즉시 실행 |

## 4. 사용법

### 준비물
Windows, Python 3.10 이상, Claude Code

### 설치와 실행

```powershell
# 1. 저장소 받기
git clone https://github.com/bokjeongman/weekly-paper-brief.git
cd weekly-paper-brief

# 2. Claude Code를 이 폴더에서 열면 스킬, MCP, hook이 자동으로 적용된다
#    (프로젝트 MCP는 처음 열 때 한 번 승인해야 한다)
claude

# 3. 한 번만 실행: 매주 월요일 09:00 자동 실행 등록
powershell -ExecutionPolicy Bypass -File scripts\register_weekly_task.ps1
```

### 수동으로 지금 만들기
Claude Code에서 "이번 주 논문 브리프 만들어 줘"라고 요청하면 스킬이 동작한다. 결과는 `kb/briefs/YYYY-MM-DD-brief.md`에 저장된다.

### 내 연구에 맞추기
`kb/seed/papers-seed.md`의 연구 문제와 읽은 논문 목록을 자기 것으로 바꾼다. 연결 판단은 이 파일을 기준으로 한다.

## 5. 결과 예시 (2026-12-13)

30편 수집 → 13편 선별 → 17편 제외 → 4편 연결 있음 (중간 1, 약함 3)

| # | 논문 | 연결 | 한 줄 요약 |
|---|---|---|---|
| 1 | DiFF3R | 🟡 중간 | 가려진 뷰의 특징을 다른 뷰로 완성하는 피드포워드 재구성 |
| 2 | MapLift | 🟠 약함 | 위성 지도 여러 장에서 건물 점군 예측 |
| 4 | TimeResGS | ⚪ 없음 | 시간 재샘플링이 가능한 4D 가우시안 스플래팅 |

### 지식베이스 그래프

![지식베이스 그래프](docs/graph.png)

`kb/graph.html`을 브라우저로 열면 볼 수 있다. 매주 브리프가 만들어질 때 자동으로 갱신된다.

- 파란 점은 시드 논문, 나머지 작은 점은 브리프 논문이다. 색은 연결 강도(🟡 중간, 🟠 약함, 회색 없음)를 뜻하고, 노란 테두리는 "먼저 읽기"로 고른 논문이다.
- 흰 점은 분야, 보라 점은 2편 이상이 공유하는 키워드다.
- 파란 선은 브리프의 "내 연구와의 연결" 문장에서 시드 논문(ComPC, LaS-Comp)을 언급해 이어진 관계다.
- 노드를 클릭하면 연구 질문과 연결 문장이, 더블클릭하면 그 노드 주변만 보는 로컬 그래프가 열린다.

## 6. 한계

- 초록만 보고 판단한다. 논문 전문은 분석하지 않는다.
- hook은 형식만 검사한다. 요약이 초록과 맞는지는 사람이 확인해야 한다.
- 수집 대상은 arXiv뿐이다. 개인 사용을 전제로 한다.
- 수집은 최근 7일만 가져오므로, 장기간 PC가 꺼져 있으면 그 사이 논문은 빠진다.

## 저장소에 포함하지 않은 파일

실행하면 자동으로 생기는 파일이라 `.gitignore`로 제외했다.

- `kb/briefs/*-raw.json`, `*-raw.md`: 수집 단계의 원본 데이터. `fetch_arxiv.py`가 매번 새로 만든다.
- `kb/briefs/run-log.txt`: 실행 기록
- `__pycache__/`: 파이썬 캐시

`kb/briefs/`의 최종 브리프(`*-brief.md`)는 결과 예시로 남겼다.

## 폴더 구성

```
.claude/skills/paper-brief/   스킬
.claude/settings.json         hook 설정
.mcp.json                     MCP 서버 설정
scripts/                      수집, MCP 서버, 형식 검사, 그래프 생성, 작업 등록
kb/seed/                      내 연구 문제와 읽은 논문
kb/briefs/                    주간 브리프 결과
kb/graph.html                 지식베이스 그래프 (build_graph.py가 생성)
docs/기획서.md                 기획서
docs/graph.png                README용 그래프 캡처
```
