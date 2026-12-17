param([switch]$All)   # -All 은 예전 호환용 (이제 항상 전부 되돌림)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "초기화 (이 도구를 쓰기 전 상태로)"
Write-Info "  다음 베타나 정식 출시 때 게임이 정상으로 켜지도록 이 도구가 바꾼 것을 전부 되돌립니다:"
Write-Info "    1) 가짜 서버 끄기"
Write-Info "    2) hosts 설정 지우기 (관리자 권한 창이 뜸 → '예')"
Write-Info "    3) 인증서 신뢰 해제"
Write-Info "    4) 게임 실행 파일을 원본으로 되돌리기 + steam_appid.txt 지우기"
Write-Info "    5) 스팀 에뮬레이터 제거 (설치했던 경우)"
Write-Info "    6) 실행 방식을 기본값으로"
Write-Info "  키트 세이브(캐릭터)는 마지막에 따로 물어봅니다. 본편 세이브는 절대 건드리지 않습니다."
Write-Info ""
$yn = Read-Host "  계속하려면 YES 를 입력하세요 (대문자)"
if ($yn -ne "YES") { Write-Info "취소했습니다"; return }

if (Test-GameRunning) { Write-Err2 "먼저 게임을 완전히 끄세요 (게임이 켜져 있으면 실행 파일을 되돌릴 수 없습니다)"; return }
$game = Get-GameDir
$py = Get-PythonExe

# ---- 1. 가짜 서버 ----
Write-Info ""
Write-Info "[1/6] 가짜 서버 끄기"
$sp = Get-StubPid
if ($sp) { Stop-Process -Id $sp -Force -ErrorAction SilentlyContinue; Write-Ok ("껐습니다 PID " + $sp) }
else { Write-Info "원래 꺼져 있음" }

# ---- 2. hosts ----
Write-Info ""
Write-Info "[2/6] hosts 설정 지우기"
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
        Write-Info "  [7] 을 다시 하고 관리자 권한 창에서 '예' 를 누르세요"
    }
} else { Write-Info "원래 설정 안 돼 있음" }

# ---- 3. 인증서 ----
Write-Info ""
Write-Info "[3/6] 인증서 신뢰 해제"
# 예전 ZIP에서 등록한 인증서까지 이름이 같은 것은 모두 지운다
if (@(Get-InstalledCaThumbprints).Count -gt 0) {
    $ca = Join-Path $P.Tools "uninstall_ca.ps1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File $ca
    if (@(Get-InstalledCaThumbprints).Count -gt 0) { Write-Warn2 "아직 남아 있습니다. certmgr.msc 에서 'MHWilds Beta Offline' 을 지우세요" } else { Write-Ok "지웠습니다" }
} else { Write-Info "원래 없음" }

# ---- 4. 게임 실행 파일 ----
Write-Info ""
Write-Info "[4/6] 게임 실행 파일을 원본으로"
$restoreFailed = $false
if (-not $game) {
    Write-Warn2 "게임 폴더를 찾지 못했습니다. 스팀 → 게임 우클릭 → 속성 → 설치된 파일 → '게임 파일 무결성 확인' 으로 되돌리세요"
    $restoreFailed = $true
} elseif (-not $py) {
    Write-Warn2 "파이썬이 없어 직접 되돌리지 못했습니다. 스팀의 '게임 파일 무결성 확인' 으로 되돌리세요"
    $restoreFailed = $true
} else {
    $patch = Join-Path $P.Tools "patch_exe.py"
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    & $py $patch --game $game --uninstall 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    $ErrorActionPreference = $prev
    $pm = Get-GamePatchMode $game
    if ($pm -eq "original") { Write-Ok "원본으로 되돌렸습니다" }
    else {
        Write-Warn2 ("게임 파일 상태: " + $pm + ". 스팀의 '게임 파일 무결성 확인' 을 한 번 해 주세요")
        $restoreFailed = $true
    }
}

# ---- 5. 스팀 에뮬레이터 ----
Write-Info ""
Write-Info "[5/6] 스팀 에뮬레이터"
if ($game -and (Test-Path -LiteralPath (Join-Path $game "steam_api64.dll.orig"))) {
    $un = Join-Path $P.Steam "uninstall_emu.ps1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File $un -GameDir $game
} else { Write-Info "설치 안 됨" }

# ---- 6. 실행 방식 ----
Write-Info ""
Write-Info "[6/6] 실행 방식을 기본값으로"
$lm = Join-Path $P.Core "launch_mode.txt"
if (Test-Path -LiteralPath $lm) { Remove-Item -LiteralPath $lm -Force; Write-Ok "기본값(exe 직접 실행)으로 돌렸습니다" }
else { Write-Info "원래 기본값" }
if ($game -and ($sc = Find-GameShortcut $game)) {
    Write-Info ("  스팀에 추가했던 바로가기 '" + $sc.Name + "' 는 스팀 라이브러리에서 우클릭 → 관리 → 「라이브러리에서 숨기기」 또는 바로가기 제거로 지우세요")
}

# ---- 키트 세이브 (선택) ----
Write-Info ""
Write-Head "키트 세이브도 지울까요?"
$reset = Join-Path $P.Tools "reset_save.py"
if (-not $py) {
    Write-Info "파이썬이 없어 세이브는 그대로 둡니다"
} else {
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    $list = @(& $py $reset --backup-root $P.Root --list 2>&1)
    $ErrorActionPreference = $prev
    $list | ForEach-Object { Write-Info ("  " + $_) }
    if (($list -join "`n") -match "지울 키트 세이브가 없습니다") {
        # 지울 게 없음
    } else {
        Write-Info ""
        Write-Info "  이 도구로 만든·가져온 캐릭터(키트 세이브)를 지우면 다음에 [2] 로 켤 때 캐릭터를 처음부터 만듭니다."
        Write-Info "  지우기 전에 _backup_save 폴더에 백업해 두니 나중에 되돌릴 수 있습니다."
        Write-Info "  본편 세이브와 정식 베타 세이브는 지우지 않습니다."
        $ans = Read-Host "  키트 세이브도 지우려면 YES 입력 (그냥 엔터 = 세이브는 그대로)"
        if ($ans -eq "YES") {
            $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
            & $py $reset --backup-root $P.Root --delete 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
            $rc = $LASTEXITCODE
            $ErrorActionPreference = $prev
            if ($rc -eq 0) { Write-Ok "키트 세이브를 지웠습니다 (백업은 _backup_save)" } else { Write-Err2 "키트 세이브를 지우지 못했습니다. 위 메시지를 확인하세요" }
        } else { Write-Info "세이브는 그대로 둡니다" }
    }
}

Write-Head "끝"
if ($restoreFailed) { Write-Warn2 "게임 실행 파일은 스팀의 '게임 파일 무결성 확인' 으로 마저 되돌려 주세요" }
Write-Info "이제 게임은 이 도구를 쓰기 전 상태입니다. 다음 베타·정식 출시 때는 스팀에서 그냥 실행하면 됩니다."
Write-Info "이 도구를 다시 쓰려면 [1] 설치부터 하면 됩니다."
Write-Info "원래 hosts 백업은 _b\tools\hosts.bak_offline, 로그는 _b\logs 에 남아 있습니다."
