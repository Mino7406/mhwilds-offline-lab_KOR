param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "실행 방식 바꾸기"

$game = Get-GameDir -Override $GameDir -Interactive
if (-not $game) { Write-Err2 "게임 폴더를 찾을 수 없습니다"; return }
$py = Get-PythonExe
if (-not $py) { Write-Err2 "파이썬이 아직 없습니다. 먼저 [1] 설치를 하세요"; return }
$patch = Join-Path $P.Tools "patch_exe.py"

$pref = Get-LaunchPref
$pm = Get-GamePatchMode $game
$pmText = switch ($pm) {
    "patched"  { "수정됨 (exe 직접 실행용)" }
    "original" { "원본 (스팀 실행용)" }
    "partial"  { "일부만 수정됨 (다시 맞춰야 함)" }
    "unknown"  { "지원하지 않는 게임 버전" }
    default    { "확인 못 함" }
}
Write-Info ("게임 폴더    : " + $game)
Write-Info ("지금 방식    : " + $(switch ($pref) { "steam" { "스팀으로 실행" } "shortcut" { "스팀 바로가기로 실행 (패드용)" } default { "exe 직접 실행 (기본)" } }))
Write-Info ("게임 파일    : " + $pmText)
Write-Info ""
Write-Info ("  [1] exe 직접 실행 (기본)" + $(if ($pref -eq "direct") { "      ← 지금" } else { "" }))
Write-Info "      스팀 플레이 버튼을 누르면 '게임이 출시되지 않음'이 뜨는 계정용."
Write-Info "      게임 실행 파일을 3곳 고치고 steam_appid.txt 를 만듭니다."
Write-Info ""
Write-Info ("  [2] 스팀으로 실행" + $(if ($pref -eq "steam") { "               ← 지금" } else { "" }))
Write-Info "      스팀 플레이 버튼으로 베타가 아직 켜지는 계정용."
Write-Info "      [1] 방식에서 켜자마자(크래시 보고 창) 튕기면 이쪽을 쓰세요."
Write-Info "      게임 파일을 원본으로 되돌리고, 게임은 스팀을 통해 켭니다."
Write-Info ""
Write-Info ("  [3] 스팀 바로가기로 실행 (패드용)" + $(if ($pref -eq "shortcut") { "  ← 지금" } else { "" }))
Write-Info "      [1] 과 같지만, 스팀에 「비 Steam 게임」으로 추가한 바로가기로 켭니다."
Write-Info "      스팀이 게임에 붙어서 PS·스위치·일반 패드도 스팀 입력으로 쓸 수 있습니다."
Write-Info "      (Xbox 패드는 [1] 에서도 보통 그냥 됩니다)"
Write-Info ""
$sel = Read-Host "  번호 선택 (그냥 엔터 = 돌아가기)"

if (($sel -in @("1", "2", "3")) -and (Test-GameRunning)) {
    Write-Err2 "먼저 게임을 완전히 끄세요"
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
            Write-Ok "exe 직접 실행 방식으로 바꿨습니다. [2] 시작으로 켜세요."
        } else {
            Write-Err2 "게임 파일을 고치지 못했습니다. 위 메시지를 확인하세요."
        }
    }
    "2" {
        Invoke-Patch "--uninstall"
        if ((Get-GamePatchMode $game) -eq "original") {
            Set-LaunchPref "steam"
            Write-Ok "스팀 실행 방식으로 바꿨습니다. [2] 시작으로 켜세요."
            Write-Info "  (가짜 서버를 켠 뒤 스팀의 플레이 버튼으로 직접 켜도 됩니다)"
            Write-Info "  스팀에서 '게임이 출시되지 않음'이 뜨면 이 계정은 [1] 방식을 써야 합니다."
        } else {
            Write-Err2 "게임 파일을 원본으로 되돌리지 못했습니다."
            Write-Info "  스팀 → 게임 우클릭 → 속성 → 설치된 파일 → '게임 파일 무결성 확인' 을 한 뒤 다시 하세요."
        }
    }
    "3" {
        Invoke-Patch "--install"
        if ((Get-GamePatchMode $game) -ne "patched") {
            Write-Err2 "게임 파일을 고치지 못했습니다. 위 메시지를 확인하세요."
            break
        }
        Set-LaunchPref "shortcut"
        Write-Ok "스팀 바로가기 실행 방식으로 바꿨습니다."
        $sc = Find-GameShortcut $game
        if ($sc) {
            Write-Ok ("스팀 바로가기 찾음: " + $sc.Name + "  (계정 " + $sc.Account + ")")
            Write-Info "  이제 [2] 시작을 누르면 이 바로가기로 게임이 켜집니다."
        } else {
            Write-Warn2 "아직 스팀에서 게임 바로가기를 찾지 못했습니다."
            Write-ShortcutHowTo $game
            Write-Info "  바로가기가 없으면 [2] 시작은 지금처럼 exe 로 바로 켭니다."
        }
    }
    default { Write-Info "돌아갑니다" }
}
