param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head (Tr "스팀 에뮬레이터 (Goldberg) - 보통은 필요 없음" "Steam emulator (Goldberg) - usually not needed")

$game = Get-GameDir -Override $GameDir -Interactive
if (-not $game) { Write-Err2 (Tr "게임 폴더를 찾을 수 없습니다" "Game folder not found"); return }

$payload  = Join-Path $P.Steam "payload\steam_api64.dll"
$manifest = Join-Path $P.Steam "install_manifest.json"
$origBak  = Join-Path $game "steam_api64.dll.orig"

$installed = Test-Path $manifest
$ready     = Test-Path $payload

Write-Info ((Tr "게임 폴더  : " "Game folder : ") + $game)
Write-Info ((Tr "에뮬 파일  : " "Emu file    : ") + $(if ($ready) { (Tr "있음" "present") } else { (Tr "없음" "none") }))
Write-Info ((Tr "현재 상태  : " "Status      : ") + $(if ($installed) { (Tr "설치됨" "installed") } else { (Tr "설치 안 됨" "not installed") }))
Write-Info ((Tr "원본 백업  : " "Orig backup : ") + $(if (Test-Path $origBak) { (Tr "있음" "present") } else { (Tr "없음" "none") }))

if (-not $ready -and -not $installed) {
    Write-Warn2 ""
    Write-Warn2 (Tr "에뮬레이터 DLL 이 없습니다. Goldberg 를 받아서 여기에 넣으세요:" "The emulator DLL is missing. Download Goldberg and put it here:")
    Write-Info  ("    " + $payload)
    Write-Info  ""
    Write-Info  (Tr "  받는 곳 (아무거나):" "  Download from (any of):")
    Write-Info  "    https://github.com/alex47exe/gse_fork/releases"
    Write-Info  "    https://github.com/metrixmedia/SteamEmulator/releases"
    Write-Info  ""
    Write-Info  (Tr "  release/regular/x64/steam_api64.dll 을 사용 (experimental 말고 일반판)" "  Use release/regular/x64/steam_api64.dll (the regular build, not experimental)")
    return
}

Write-Info ""
Write-Info (Tr "  용도: 나중에 스팀이 이 게임 실행을 막으면," "  Purpose: if Steam ever blocks this game from starting,")
Write-Info (Tr "        에뮬레이터를 깔아 스팀 없이 exe 를 실행할 수 있습니다." "        the emulator lets you run the exe without Steam.")
Write-Info ""
Write-Info (Tr "  [1] 에뮬레이터 설치" "  [1] Install emulator")
Write-Info (Tr "  [2] 에뮬레이터 제거 (원본 DLL 복원)" "  [2] Remove emulator (restore original DLL)")
Write-Info (Tr "  [0] 돌아가기" "  [0] Back")
Write-Info ""
$sel = Read-Host (Tr "  번호 선택" "  Choose a number")

switch ($sel) {
    "1" {
        if (Test-GameRunning) { Write-Err2 (Tr "먼저 게임을 완전히 끄세요" "Close the game completely first"); return }
        if (Get-Process steam -ErrorAction SilentlyContinue) {
            Write-Warn2 (Tr "스팀이 켜져 있어서 steam_api64.dll 을 쓰고 있습니다" "Steam is running and using steam_api64.dll")
            $yn = Read-Host (Tr "  스팀을 껐나요? (y/n)" "  Did you quit Steam? (y/n)")
            if ($yn -ne "y") { Write-Info (Tr "취소했습니다" "Cancelled"); return }
        }
        $script = Join-Path $P.Steam "install_emu.ps1"
        & powershell -NoProfile -ExecutionPolicy Bypass -File $script -GameDir $game
    }
    "2" {
        if (Test-GameRunning) { Write-Err2 (Tr "먼저 게임을 완전히 끄세요" "Close the game completely first"); return }
        $script = Join-Path $P.Steam "uninstall_emu.ps1"
        & powershell -NoProfile -ExecutionPolicy Bypass -File $script -GameDir $game
    }
    default { Write-Info (Tr "돌아갑니다" "Going back") }
}
