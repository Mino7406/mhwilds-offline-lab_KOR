param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head (Tr "실행 방식 바꾸기" "Change launch mode")

$game = Get-GameDir -Override $GameDir -Interactive
if (-not $game) { Write-Err2 (Tr "게임 폴더를 찾을 수 없습니다" "Game folder not found"); return }
$py = Get-PythonExe
if (-not $py) { Write-Err2 (Tr "파이썬이 아직 없습니다. 먼저 [1] 설치를 하세요" "No Python yet. Run [1] Install first"); return }
$patch = Join-Path $P.Tools "patch_exe.py"

$pref = Get-LaunchPref
$pm = Get-GamePatchMode $game
$pmText = switch ($pm) {
    "patched"  { (Tr "수정됨 (exe 직접 실행용)" "patched (for running the exe directly)") }
    "original" { (Tr "원본 (스팀 실행용)" "original (for running via Steam)") }
    "partial"  { (Tr "일부만 수정됨 (다시 맞춰야 함)" "partly patched (needs fixing)") }
    "unknown"  { (Tr "지원하지 않는 게임 버전" "unsupported game version") }
    default    { (Tr "확인 못 함" "could not check") }
}
Write-Info ((Tr "게임 폴더    : " "Game folder : ") + $game)
Write-Info ((Tr "지금 방식    : " "Current mode: ") + $(switch ($pref) { "steam" { (Tr "스팀으로 실행" "Run via Steam") } "shortcut" { (Tr "스팀 바로가기로 실행" "Run via Steam shortcut") } default { (Tr "exe 직접 실행 (기본)" "Run exe directly (default)") } }))
Write-Info ((Tr "게임 파일    : " "Game files  : ") + $pmText)
Write-Info ""
Write-Info ((Tr "  [1] exe 직접 실행 (기본)" "  [1] Run exe directly (default)") + $(if ($pref -eq "direct") { (Tr "      ← 지금" "            <- current") } else { "" }))
Write-Info (Tr "      스팀 플레이 버튼을 누르면 '게임이 출시되지 않음'이 뜨는 계정용." "      For accounts where Steam's Play button shows 'game not released'.")
Write-Info (Tr "      게임 실행 파일을 3곳 고치고 steam_appid.txt 를 만듭니다." "      Patches 3 spots in the game exe and creates steam_appid.txt.")
Write-Info ""
Write-Info ((Tr "  [2] 스팀으로 실행" "  [2] Run via Steam") + $(if ($pref -eq "steam") { (Tr "               ← 지금" "                         <- current") } else { "" }))
Write-Info (Tr "      스팀 플레이 버튼으로 베타가 아직 켜지는 계정용." "      For accounts where the beta still starts from Steam's Play button.")
Write-Info (Tr "      [1] 방식에서 켜자마자(크래시 보고 창) 튕기면 이쪽을 쓰세요." "      Use this if mode [1] crashes right away (crash report window).")
Write-Info (Tr "      게임 파일을 원본으로 되돌리고, 게임은 스팀을 통해 켭니다." "      Restores the original game files and starts the game through Steam.")
Write-Info ""
Write-Info ((Tr "  [3] 스팀 바로가기로 실행 (권장하지 않음)" "  [3] Run via Steam shortcut (not recommended)") + $(if ($pref -eq "shortcut") { (Tr "  ← 지금" "  <- current") } else { "" }))
Write-Info (Tr "      [1] 과 같지만, 스팀에 「비 Steam 게임」으로 추가한 바로가기로 켭니다." "      Same as [1], but starts through a shortcut added to Steam as a 'Non-Steam Game'.")
Write-Info (Tr "      이 방식에서는 게임이 다른 번호로 스팀에 붙어서 대부분의 패드가 안 됩니다." "      In this mode the game attaches to Steam under another ID, so most pads do not work.")
Write-Info (Tr "      패드는 [1] 에서 됩니다 (키트의 패드 고정 winmm.dll 이 본편 없이도 되게 함)." "      Pads work in [1] (the kit's gamepad fix winmm.dll makes them work without the main game).")
Write-Info ""
$sel = Read-Host (Tr "  번호 선택 (그냥 엔터 = 돌아가기)" "  Choose a number (just Enter = back)")

if (($sel -in @("1", "2", "3")) -and (Test-GameRunning)) {
    Write-Err2 (Tr "먼저 게임을 완전히 끄세요" "Close the game completely first")
    return
}

function Invoke-Patch([string]$arg) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $py $patch --game $game $arg 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    $ErrorActionPreference = $prev
}

switch ($sel) {
    "1" {
        Invoke-Patch "--install"
        if ((Get-GamePatchMode $game) -eq "patched") {
            Set-LaunchPref "direct"
            [void](Install-SteamInputFix $game)
            Write-Ok (Tr "exe 직접 실행 방식으로 바꿨습니다. [2] 시작으로 켜세요." "Switched to running the exe directly. Start with [2] Start.")
        } else {
            Write-Err2 (Tr "게임 파일을 고치지 못했습니다. 위 메시지를 확인하세요." "Could not patch the game files. Check the messages above.")
        }
    }
    "2" {
        Invoke-Patch "--uninstall"
        if ((Get-GamePatchMode $game) -eq "original") {
            Set-LaunchPref "steam"
            [void](Uninstall-SteamInputFix $game)
            Write-Ok (Tr "스팀 실행 방식으로 바꿨습니다. [2] 시작으로 켜세요." "Switched to Steam launch mode. Start with [2] Start.")
            Write-Info (Tr "  (가짜 서버를 켠 뒤 스팀의 플레이 버튼으로 직접 켜도 됩니다)" "  (you can also start the fake server and then press Play in Steam yourself)")
            Write-Info (Tr "  스팀에서 '게임이 출시되지 않음'이 뜨면 이 계정은 [1] 방식을 써야 합니다." "  If Steam shows 'game not released', this account must use mode [1].")
        } else {
            Write-Err2 (Tr "게임 파일을 원본으로 되돌리지 못했습니다." "Could not restore the original game files.")
            Write-Info (Tr "  스팀 → 게임 우클릭 → 속성 → 설치된 파일 → '게임 파일 무결성 확인' 을 한 뒤 다시 하세요." "  Steam -> right-click the game -> Properties -> Installed Files -> 'Verify integrity of game files', then try again.")
        }
    }
    "3" {
        Invoke-Patch "--install"
        if ((Get-GamePatchMode $game) -ne "patched") {
            Write-Err2 (Tr "게임 파일을 고치지 못했습니다. 위 메시지를 확인하세요." "Could not patch the game files. Check the messages above.")
            break
        }
        Set-LaunchPref "shortcut"
        [void](Install-SteamInputFix $game)
        Write-Ok (Tr "스팀 바로가기 실행 방식으로 바꿨습니다." "Switched to Steam shortcut launch mode.")
        $sc = Find-GameShortcut $game
        if ($sc) {
            Write-Ok ((Tr "스팀 바로가기 찾음: " "Steam shortcut found: ") + $sc.Name + (Tr "  (계정 " "  (account ") + $sc.Account + ")")
            Write-Info (Tr "  이제 [2] 시작을 누르면 이 바로가기로 게임이 켜집니다." "  [2] Start will now launch the game through this shortcut.")
        } else {
            Write-Warn2 (Tr "아직 스팀에서 게임 바로가기를 찾지 못했습니다." "Could not find the game shortcut in Steam yet.")
            Write-Info (Tr "  키트가 스팀에 「비 Steam 게임」 바로가기를 자동으로 추가할 수 있습니다." "  The kit can add a 'Non-Steam Game' shortcut to Steam automatically.")
            Write-Info (Tr "  스팀이 켜져 있으면 잠깐 꺼졌다가 다시 켜집니다 (다운로드·채팅이 잠깐 끊김)." "  If Steam is running it closes for a moment and starts again (downloads and chat pause briefly).")
            $yn = Read-Host (Tr "  자동으로 추가할까요? (y/n)" "  Add it automatically? (y/n)")
            if ($yn -match '^[yY]') {
                [void](Invoke-GameShortcutChange $game)
                $sc = Find-GameShortcut $game
            }
            if ($sc) {
                Write-Ok ((Tr "스팀 바로가기 찾음: " "Steam shortcut found: ") + $sc.Name + (Tr "  (계정 " "  (account ") + $sc.Account + ")")
                Write-Info (Tr "  이제 [2] 시작을 누르면 이 바로가기로 게임이 켜집니다." "  [2] Start will now launch the game through this shortcut.")
            } else {
                Write-ShortcutHowTo $game
                Write-Info (Tr "  바로가기가 없으면 [2] 시작은 지금처럼 exe 로 바로 켭니다." "  Without a shortcut, [2] Start launches the exe directly as before.")
            }
        }
    }
    default { Write-Info (Tr "돌아갑니다" "Going back") }
}
