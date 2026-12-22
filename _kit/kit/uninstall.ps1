param([switch]$All)   # -All 은 예전 호환용 (이제 항상 전부 되돌림)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head (Tr "초기화 (이 도구를 쓰기 전 상태로)" "Reset (back to the state before this tool)")
Write-Info (Tr "  다음 베타나 정식 출시 때 게임이 정상으로 켜지도록 이 도구가 바꾼 것을 전부 되돌립니다:" "  Undoes everything this tool changed, so the game starts normally for the next beta or the full release:")
Write-Info (Tr "    1) 가짜 서버 끄기" "    1) Stop the fake server")
Write-Info (Tr "    2) hosts 설정 지우기 (관리자 권한 창이 뜸 → '예')" "    2) Remove hosts entries (an administrator prompt appears -> 'Yes')")
Write-Info (Tr "    3) 인증서 신뢰 해제" "    3) Untrust the certificate")
Write-Info (Tr "    4) 게임 실행 파일을 원본으로 되돌리기 + steam_appid.txt·winmm.dll(패드 고정) 지우기" "    4) Restore the original game exe + delete steam_appid.txt and winmm.dll (gamepad fix)")
Write-Info (Tr "    5) 스팀 에뮬레이터 제거 (설치했던 경우)" "    5) Remove the Steam emulator (if installed)")
Write-Info (Tr "    6) 실행 방식을 기본값으로" "    6) Reset the launch mode to default")
Write-Info (Tr "    [+] 추가 콘텐츠가 설치한 파일 복구 (기존 모드 유지)" "    [+] Restore optional content files and keep pre-existing mods")
Write-Info (Tr "  키트 세이브(캐릭터)는 마지막에 따로 물어봅니다. 본편 세이브는 절대 건드리지 않습니다." "  The kit save (character) is asked about separately at the end. The main-game save is never touched.")
$game = Get-GameDir
$py = Get-PythonExe
# [C]로 놓은 캠프는 초기화해도 세이브에 남는다. 베타 상한보다 많을 때만 알리고, 읽지 못하면 그냥 넘어간다.
$camps = Join-Path $P.Tools "temp_camps.py"
if ($game -and $py -and (Test-Path -LiteralPath $camps)) {
    $prev = $ErrorActionPreference; $ErrorActionPreference = "SilentlyContinue"
    & $py -B $camps --game $game --over-limit 2>$null | Out-Null
    $campRc = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($campRc -eq 5) {
        Write-Warn2 (Tr "임시 캠프가 베타 기본 상한보다 많이 놓여 있고, 초기화해도 세이브에 남습니다. 캠프를 걷으려면 먼저 [C] → [2]를 하세요." "More temporary camps are set than the beta's default limit, and a reset leaves them in the save. To take them down, run [C] -> [2] first.")
    }
}
Write-Info ""
$yn = Read-Host (Tr "  계속하려면 YES 를 입력하세요 (대문자)" "  Type YES to continue (capital letters)")
if ($yn -ne "YES") { Write-Info (Tr "취소했습니다" "Cancelled"); return }

if (Test-GameRunning) { Write-Err2 (Tr "먼저 게임을 완전히 끄세요 (게임이 켜져 있으면 실행 파일을 되돌릴 수 없습니다)" "Close the game completely first (the exe cannot be restored while the game is running)"); return }

if ($game -and (Test-Path -LiteralPath (Join-Path $game "_offline_lab_content"))) {
    if (-not $py) { Write-Err2 (Tr "추가 콘텐츠 복구에 Python이 필요합니다." "Python is required to restore optional content."); return }
    & $py -B -u (Join-Path $P.Tools "content.py") --game $game --remove
    if ($LASTEXITCODE -ne 0) { Write-Err2 (Tr "추가 콘텐츠 복구 실패. 위 메시지를 확인하세요." "Could not restore optional content. See above."); return }
}

# ---- 1. 가짜 서버 ----
Write-Info ""
Write-Info (Tr "[1/6] 가짜 서버 끄기" "[1/6] Stopping the fake server")
$sp = Get-StubPid
if ($sp) { Stop-Process -Id $sp -Force -ErrorAction SilentlyContinue; Write-Ok ((Tr "껐습니다 PID " "Stopped PID ") + $sp) }
else { Write-Info (Tr "원래 꺼져 있음" "already off") }

# ---- 2. hosts ----
Write-Info ""
Write-Info (Tr "[2/6] hosts 설정 지우기" "[2/6] Removing hosts entries")
if (Get-HostsSessionPid) { [void](Stop-HostsSession -Quiet) }
if (Test-HostsConfigured) {
    $hs = Join-Path $P.Tools "uninstall_hosts.ps1"
    try {
        Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$hs`"" -Wait -ErrorAction Stop
        Start-Sleep -Seconds 1
        if (Test-HostsConfigured) { Write-HostsStuckHelp }
        else { Write-Ok (Tr "지웠습니다" "Removed") }
    } catch {
        Write-Err2 ((Tr "관리자 권한 창이 거부됐습니다: " "The administrator prompt was declined: ") + $_.Exception.Message)
        Write-Info (Tr "  [7] 을 다시 하고 관리자 권한 창에서 '예' 를 누르세요" "  Run [7] again and click 'Yes' on the administrator prompt")
    }
} else { Write-Info (Tr "원래 설정 안 돼 있음" "was not set") }

# ---- 3. 인증서 ----
Write-Info ""
Write-Info (Tr "[3/6] 인증서 신뢰 해제" "[3/6] Untrusting the certificate")
# 예전 ZIP에서 등록한 인증서까지 이름이 같은 것은 모두 지운다
if (@(Get-InstalledCaThumbprints).Count -gt 0) {
    $ca = Join-Path $P.Tools "uninstall_ca.ps1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File $ca
    if (@(Get-InstalledCaThumbprints).Count -gt 0) { Write-Warn2 (Tr "아직 남아 있습니다. certmgr.msc 에서 'MHWilds Beta Offline' 을 지우세요" "Still there. Remove 'MHWilds Beta Offline' in certmgr.msc") } else { Write-Ok (Tr "지웠습니다" "Removed") }
} else { Write-Info (Tr "원래 없음" "was not there") }

# ---- 4. 게임 실행 파일 ----
Write-Info ""
Write-Info (Tr "[4/6] 게임 실행 파일을 원본으로" "[4/6] Restoring the original game exe")
$restoreFailed = $false
if (-not $game) {
    Write-Warn2 (Tr "게임 폴더를 찾지 못했습니다. 스팀 → 게임 우클릭 → 속성 → 설치된 파일 → '게임 파일 무결성 확인' 으로 되돌리세요" "Game folder not found. Restore it with Steam -> right-click the game -> Properties -> Installed Files -> 'Verify integrity of game files'")
    $restoreFailed = $true
} elseif (-not $py) {
    Write-Warn2 (Tr "파이썬이 없어 직접 되돌리지 못했습니다. 스팀의 '게임 파일 무결성 확인' 으로 되돌리세요" "No Python, so it could not be restored directly. Use Steam's 'Verify integrity of game files'")
    $restoreFailed = $true
} else {
    $patch = Join-Path $P.Tools "patch_exe.py"
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    & $py $patch --game $game --uninstall 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    $ErrorActionPreference = $prev
    if (-not (Uninstall-SteamInputFix $game)) { $restoreFailed = $true }
    $pm = Get-GamePatchMode $game
    if ($pm -eq "original") { Write-Ok (Tr "원본으로 되돌렸습니다" "Restored the original") }
    else {
        Write-Warn2 ((Tr "게임 파일 상태: " "Game file state: ") + $pm + (Tr ". 스팀의 '게임 파일 무결성 확인' 을 한 번 해 주세요" ". Please run Steam's 'Verify integrity of game files' once"))
        $restoreFailed = $true
    }
}

# ---- 5. 스팀 에뮬레이터 ----
Write-Info ""
Write-Info (Tr "[5/6] 스팀 에뮬레이터" "[5/6] Steam emulator")
if ($game -and (Test-Path -LiteralPath (Join-Path $game "steam_api64.dll.orig"))) {
    $un = Join-Path $P.Steam "uninstall_emu.ps1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File $un -GameDir $game
} else { Write-Info (Tr "설치 안 됨" "not installed") }

# ---- 6. 실행 방식 ----
Write-Info ""
Write-Info (Tr "[6/6] 실행 방식을 기본값으로" "[6/6] Resetting the launch mode")
$lm = Join-Path $P.Core "launch_mode.txt"
if (Test-Path -LiteralPath $lm) { Remove-Item -LiteralPath $lm -Force; Write-Ok (Tr "기본값(exe 직접 실행)으로 돌렸습니다" "Reset to default (run exe directly)") }
else { Write-Info (Tr "원래 기본값" "already default") }
# 기억해 둔 게임 폴더도 지운다 ($game 은 맨 위에서 이미 구했음)
Remove-Item -LiteralPath (Get-GameDirFile) -Force -ErrorAction SilentlyContinue
if ($game -and ($sc = Find-GameShortcut $game)) {
    if ($sc.Name -eq $KIT_SHORTCUT_NAME) {
        # 키트가 자동으로 넣은 바로가기는 키트가 지운다 (스팀이 잠깐 꺼졌다 켜짐)
        [void](Invoke-GameShortcutChange $game -Remove)
    } else {
        Write-Info ((Tr "  스팀에 추가했던 바로가기 '" "  Remove the shortcut '") + $sc.Name + (Tr "' 는 스팀 라이브러리에서 우클릭 → 관리 → 「라이브러리에서 숨기기」 또는 바로가기 제거로 지우세요" "' you added to Steam yourself: right-click it in the Steam library -> Manage -> 'Hide this game' or remove the shortcut"))
    }
}

# ---- 키트 세이브 (선택) ----
Write-Info ""
Write-Head (Tr "키트 세이브도 지울까요?" "Delete the kit save too?")
$reset = Join-Path $P.Tools "reset_save.py"
if (-not $py) {
    Write-Info (Tr "파이썬이 없어 세이브는 그대로 둡니다" "No Python, so the save is kept")
} else {
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    $list = @(& $py $reset --backup-root $P.Root --list 2>&1)
    $listRc = $LASTEXITCODE
    $ErrorActionPreference = $prev
    $list | ForEach-Object { Write-Info ("  " + $_) }
    if ($listRc -eq 3) {
        # 지울 게 없음
    } else {
        Write-Info ""
        Write-Info (Tr "  이 도구로 만든·가져온 캐릭터(키트 세이브)를 지우면 다음에 [2] 로 켤 때 캐릭터를 처음부터 만듭니다." "  If you delete the character made or imported with this tool (kit save), you create a new one next time you start with [2].")
        Write-Info (Tr "  지우기 전에 _backup_save 폴더에 백업해 두니 나중에 되돌릴 수 있습니다." "  It is backed up to the _backup_save folder first, so you can restore it later.")
        Write-Info (Tr "  본편 세이브와 정식 베타 세이브는 지우지 않습니다." "  The main-game save and the official beta save are not deleted.")
        $ans = Read-Host (Tr "  키트 세이브도 지우려면 YES 입력 (그냥 엔터 = 세이브는 그대로)" "  Type YES to delete the kit save too (just Enter = keep the save)")
        if ($ans -eq "YES") {
            $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
            & $py $reset --backup-root $P.Root --delete 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
            $rc = $LASTEXITCODE
            $ErrorActionPreference = $prev
            if ($rc -eq 0) { Write-Ok (Tr "키트 세이브를 지웠습니다 (백업은 _backup_save)" "Kit save deleted (backup in _backup_save)") } else { Write-Err2 (Tr "키트 세이브를 지우지 못했습니다. 위 메시지를 확인하세요" "Could not delete the kit save. Check the messages above") }
        } else { Write-Info (Tr "세이브는 그대로 둡니다" "Keeping the save") }
    }
}

Write-Head (Tr "끝" "Done")
if ($restoreFailed) { Write-Warn2 (Tr "게임 실행 파일은 스팀의 '게임 파일 무결성 확인' 으로 마저 되돌려 주세요" "Please finish restoring the game exe with Steam's 'Verify integrity of game files'") }
Write-Info (Tr "이제 게임은 이 도구를 쓰기 전 상태입니다. 다음 베타·정식 출시 때는 스팀에서 그냥 실행하면 됩니다." "The game is now back to the state before this tool. For the next beta or the full release, just start it from Steam.")
Write-Info (Tr "이 도구를 다시 쓰려면 [1] 설치부터 하면 됩니다." "To use this tool again, start with [1] Install.")
Write-Info (Tr "원래 hosts 백업은 _b\tools\hosts.bak_offline, 로그는 _b\logs 에 남아 있습니다." "The original hosts backup stays in _b\tools\hosts.bak_offline, logs in _b\logs.")
