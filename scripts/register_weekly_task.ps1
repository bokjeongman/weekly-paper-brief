# 주간 논문 브리프 작업을 Windows 작업 스케줄러에 등록한다.
# 한 번만 실행하면 된다:  powershell -ExecutionPolicy Bypass -File scripts\register_weekly_task.ps1
# 시간대는 이 PC의 로컬 시간(KST 기준)이다.

$TaskName = "WeeklyPaperBrief"
$Script = Join-Path $PSScriptRoot "run_weekly_brief.ps1"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$Script`""

$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 9:00AM

# StartWhenAvailable: 예약 시각에 꺼져 있었다면 켜지는 즉시 실행한다 (누락 보충)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Settings $settings -Description "매주 월요일 09:00 관심 분야 논문 브리프 생성" -Force | Out-Null

Write-Host "등록 완료: $TaskName (매주 월요일 09:00, 놓치면 즉시 실행)"
Write-Host "확인: Get-ScheduledTask -TaskName $TaskName"
