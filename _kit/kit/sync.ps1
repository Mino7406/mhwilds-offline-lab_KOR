# [2] 시작이 게임을 켜기 전에 부른다: 예전 판으로 해 둔 [1]·[+]·[C]·[4]·[5] 를 이 판에 맞춘다. 묻지 않는다.
# 실패해도 게임은 켤 수 있다. 사용자가 켜지 않겠다고 했을 때만 $global:KitStartStop 을 켜고, start.ps1 이 그것을 본다.
# (결과를 돌려주는 방식은 쓰지 않는다. 받는 쪽이 출력을 담으면 파이썬의 진행 숫자가 화면에 안 나온다.)
param([Parameter(Mandatory = $true)][string]$GameDir)
. (Join-Path $PSScriptRoot "common.ps1")
$ErrorActionPreference = "Continue"
$P = Get-KitPaths
$py = Get-PythonExe
if (-not $py -or (Test-GameRunning)) { return }      # 켜져 있는 게임의 파일과 세이브는 건드리지 않는다
$pref = Get-LaunchPref

# ---- [1] 게임 실행 파일: 예전 판이 일부만 고쳐 둔 것 ----
if ((Get-GamePatchMode $GameDir) -eq "partial") {
    Write-Info (Tr "게임 실행 파일을 이 버전에 맞추는 중 ..." "Bringing the game exe up to this version ...")
    $what = if ($pref -eq "steam") { "--uninstall" } else { "--install" }
    & $py -B (Join-Path $P.Tools "patch_exe.py") --game $GameDir $what | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    if ($LASTEXITCODE -ne 0) { Write-Warn2 (Tr "맞추지 못했습니다. 게임이 안 켜지면 [1] 설치를 다시 하세요." "Could not do it. If the game does not start, run [1] Install again.") }
}

# ---- [+]·[C] 추가 콘텐츠: 설치한 적이 있고 이 판에서 달라진 파일이 있을 때만 ----
# 맞추지 못하면 게임을 켜기 전에 이유를 보여 주고 기다린다. 그냥 켜면 글이 곧바로 지나가서, 업데이트했는데
# 새 몬스터가 안 보이는 까닭을 알 수 없었다 (12-27 제보).
function Wait-BeforeGame([string]$msg) {
    Write-Err2 $msg
    Write-Info ""
    $a = [string](Read-Host (Tr "  엔터 = 지금 깔린 것으로 게임 켜기,  N = 켜지 않고 메뉴로" "  Enter = start the game with what is installed,  N = back to the menu"))
    return ($a.Trim() -notmatch '^[nN]')
}
$tool = Join-Path $P.Tools "content.py"
$state = Get-ContentState $GameDir
if ($state -eq "none") {
    Write-Info (Tr "본편 몬스터는 설치돼 있지 않습니다. 추가하려면 메뉴 [+] 를 하세요 (와일즈 본편이 있어야 합니다)." "The main-game monsters are not installed. Add them with menu [+] (requires Monster Hunter Wilds).")
} elseif ($state -ne "ok") {
    Write-Info (Tr "본편 몬스터 설치 상태를 확인하는 중 ..." "Checking the installed main-game monsters ...")
    $said = (& $py -B $tool --game $GameDir --pending 2>&1 | Out-String).Trim()
    $code = $LASTEXITCODE
    if ($code -eq 20) {
        Write-Head (Tr "추가 몬스터를 이 버전에 맞추는 중 (한 번만 합니다)" "Updating additional monsters to this version (once only)")
        & $py -B -u $tool --game $GameDir
        $code = $LASTEXITCODE
        if ($code -eq 0) {
            Write-Ok (Tr "추가 몬스터 업데이트 완료" "Additional monsters updated")
        } else {
            $msg = Tr "추가 몬스터를 이 버전에 맞추지 못했습니다. 이유는 위에 적혀 있습니다. 새로 추가된 몬스터는 나오지 않습니다. 메뉴의 [+] 로 다시 할 수 있습니다." "Could not update the additional monsters; the reason is written above. New monsters will not appear. You can try again with [+] in the menu."
            if ($code -eq 3) { $msg = Tr "본편 폴더를 찾지 못해 추가 몬스터를 이 버전에 맞추지 못했습니다. 메뉴의 [+] 에서 본편 폴더를 한 번 넣어 주면 다음부터는 자동으로 됩니다." "The main game folder was not found, so the additional monsters could not be updated. Enter it once in menu [+]; after that it works by itself." }
            if (-not (Wait-BeforeGame $msg)) { $global:KitStartStop = $true; return }
        }
    } elseif ($code -ne 0) {
        if ($said) { Write-Info ("  " + $said) }
        if (-not (Wait-BeforeGame (Tr "추가 몬스터가 이 버전에 맞는지 확인하지 못했습니다. 키트 파일이 덜 풀렸거나 손상된 것일 수 있으니 [8] 업데이트나 새 ZIP 으로 키트를 다시 받아 보세요." "Could not check whether the additional monsters match this version. Kit files may be missing or damaged; get the kit again with [8] Update or a new ZIP."))) { $global:KitStartStop = $true; return }
    }
}

# ---- [4]·[5] 키트 세이브 (복장·고우키는 [+] 가 깐 자료를 보고 정하므로 마지막에) ----
$saveArgs = @("-B", "-u", (Join-Path $P.Tools "save_sync.py"), "--backup-root", $P.Root, "--game", $GameDir)
if ($pref -eq "steam") { $saveArgs += "--steam-mode" }
& $py @saveArgs
