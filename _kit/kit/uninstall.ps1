param([switch]$All)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "제거"
Write-Info "  이 도구를 쓰기 전 상태로 되돌립니다:"
Write-Info "    1) 가짜 서버 끄기"
Write-Info "    2) hosts 설정 지우기 (관리자 권한 창이 뜸 → '예')"
Write-Info "    3) 인증서 신뢰 해제"
Write-Info "    4) 스팀 에뮬레이터 확인"
Write-Info ""
$yn = Read-Host "  계속하려면 YES 를 입력하세요 (대문자)"
if ($yn -ne "YES") { Write-Info "취소했습니다"; return }

# ---- 1. 停桩 ----
Write-Info ""
Write-Info "[1/4] 가짜 서버 끄기"
$sp = Get-StubPid
if ($sp) { Stop-Process -Id $sp -Force -ErrorAction SilentlyContinue; Write-Ok ("껐습니다 PID " + $sp) }
else { Write-Info "원래 꺼져 있음" }

# ---- 2. hosts ----
Write-Info ""
Write-Info "[2/4] hosts 설정 지우기"
if (Get-HostsSessionPid) { [void](Stop-HostsSession -Quiet) }
if (Test-HostsConfigured) {
    $hs = Join-Path $P.Tools "uninstall_hosts.ps1"
    try {
        Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$hs`"" -Wait -ErrorAction Stop
        Start-Sleep -Seconds 1
        if (Test-HostsConfigured) { Write-Err2 "hosts 설정이 아직 남아 있습니다. [7] 을 다시 하세요" }
        else { Write-Ok "지웠습니다" }
    } catch {
        Write-Err2 ("관리자 권한 창이 거부됐습니다: " + $_.Exception.Message)
        Write-Info  ("직접 실행: powershell -ExecutionPolicy Bypass -File `"" + $hs + "`"")
    }
} else { Write-Info "원래 설정 안 돼 있음" }

# ---- 3. CA ----
Write-Info ""
Write-Info "[3/4] 인증서 신뢰 해제"
# 예전 ZIP에서 등록한 인증서까지 이름이 같은 것은 모두 지운다
if (@(Get-InstalledCaThumbprints).Count -gt 0) {
    $ca = Join-Path $P.Tools "uninstall_ca.ps1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File $ca
    if (@(Get-InstalledCaThumbprints).Count -gt 0) { Write-Warn2 "아직 남아 있습니다. certmgr.msc 에서 'MHWilds Beta Offline' 을 지우세요" } else { Write-Ok "지웠습니다" }
} else { Write-Info "원래 없음" }

# ---- 4. Steam 伪装 ----
Write-Info ""
Write-Info "[4/4] 스팀 에뮬레이터"
if ($All) {
    $game = Get-GameDir -Interactive
    if ($game) {
        $un = Join-Path $P.Steam "uninstall_emu.ps1"
        if (Test-Path $un) { & powershell -NoProfile -ExecutionPolicy Bypass -File $un -GameDir $game }
    }
} else {
    if (Test-Path (Join-Path $P.Steam "install_manifest.json")) {
        Write-Warn2 "에뮬레이터가 설치돼 있습니다. 지우려면 메뉴 [9] → 2 에서 제거하세요"
    } else { Write-Info "설치 안 됨" }
}

Write-Head "끝"
Write-Info "원래 hosts 백업은 _b\tools\hosts.bak_offline 에 남아 있습니다"
Write-Info "로그는 _b\logs 에 남아 있습니다. 필요 없으면 폴더째 지워도 됩니다."
