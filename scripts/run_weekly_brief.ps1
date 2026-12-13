# 주간 논문 브리프 실행 (작업 스케줄러가 매주 월요일 09:00에 호출)
# 1) arXiv 수집  2) Claude Code로 paper-brief 스킬 실행  3) 실행 기록을 run-log.txt에 남김

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectDir
$env:PYTHONUTF8 = "1"

$briefDir = Join-Path $ProjectDir "kb\briefs"
New-Item -ItemType Directory -Force -Path $briefDir | Out-Null
$log = Join-Path $briefDir "run-log.txt"

"[$(Get-Date -Format s)] 시작" | Add-Content $log

try {
    python scripts\fetch_arxiv.py --days 7 --max 10
    if ($LASTEXITCODE -ne 0) { throw "수집 실패 (exit $LASTEXITCODE)" }

    # Claude에는 Bash 권한이 필요 없다. 수집은 위에서 끝났고, Claude는 결과 파일을 읽고 브리프를 쓴다.
    claude -p "paper-brief 스킬로 이번 주 논문 브리프를 만들어 줘. 수집은 이미 끝났으니 오늘 날짜의 kb/briefs/YYYY-MM-DD-raw.json을 읽어라. 결과는 kb/briefs/YYYY-MM-DD-brief.md에 저장하고, 형식 검사 hook이 통과할 때까지 고쳐라." `
        --permission-mode acceptEdits `
        --allowedTools Read Write Edit Glob Grep
    if ($LASTEXITCODE -ne 0) { throw "Claude 실행 실패 (exit $LASTEXITCODE)" }

    # 브리프가 쌓일 때마다 지식베이스 그래프(kb/graph.html)를 다시 만든다.
    python scripts\build_graph.py
    if ($LASTEXITCODE -ne 0) { throw "그래프 생성 실패 (exit $LASTEXITCODE)" }

    "[$(Get-Date -Format s)] 완료" | Add-Content $log
}
catch {
    "[$(Get-Date -Format s)] 실패: $($_.Exception.Message)" | Add-Content $log
    exit 1
}
