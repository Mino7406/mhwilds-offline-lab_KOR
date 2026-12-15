param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "스팀 에뮬레이터 (Goldberg) - 보통은 필요 없음"

$game = Get-GameDir -Override $GameDir -Interactive
if (-not $game) { Write-Err2 "게임 폴더를 찾을 수 없습니다"; return }

$payload  = Join-Path $P.Steam "payload\steam_api64.dll"
$manifest = Join-Path $P.Steam "install_manifest.json"
$origBak  = Join-Path $game "steam_api64.dll.orig"

$installed = Test-Path $manifest
$ready     = Test-Path $payload

Write-Info ("게임 폴더  : " + $game)
Write-Info ("에뮬 파일  : " + $(if ($ready) { "있음" } else { "없음" }))
Write-Info ("현재 상태  : " + $(if ($installed) { "설치됨" } else { "설치 안 됨" }))
Write-Info ("원본 백업  : " + $(if (Test-Path $origBak) { "있음" } else { "없음" }))

if (-not $ready -and -not $installed) {
    Write-Warn2 ""
    Write-Warn2 "에뮬레이터 DLL 이 없습니다. Goldberg 를 받아서 여기에 넣으세요:"
    Write-Info  ("    " + $payload)
    Write-Info  ""
    Write-Info  "  받는 곳 (아무거나):"
    Write-Info  "    https://github.com/alex47exe/gse_fork/releases"
    Write-Info  "    https://github.com/metrixmedia/SteamEmulator/releases"
    Write-Info  ""
    Write-Info  "  release/regular/x64/steam_api64.dll 을 사용 (experimental 말고 일반판)"
    return
}

Write-Info ""
Write-Info "  용도: 나중에 스팀이 이 게임 실행을 막으면,"
Write-Info "        에뮬레이터를 깔아 스팀 없이 exe 를 실행할 수 있습니다."
Write-Info ""
Write-Info "  [1] 에뮬레이터 설치"
Write-Info "  [2] 에뮬레이터 제거 (원본 DLL 복원)"
Write-Info "  [0] 돌아가기"
Write-Info ""
$sel = Read-Host "  번호 선택"

switch ($sel) {
    "1" {
        if (Test-GameRunning) { Write-Err2 "먼저 게임을 완전히 끄세요"; return }
        if (Get-Process steam -ErrorAction SilentlyContinue) {
            Write-Warn2 "스팀이 켜져 있어서 steam_api64.dll 을 쓰고 있습니다"
            $yn = Read-Host "  스팀을 껐나요? (y/n)"
            if ($yn -ne "y") { Write-Info "취소했습니다"; return }
        }
        $script = Join-Path $P.Steam "install_emu.ps1"
        & powershell -NoProfile -ExecutionPolicy Bypass -File $script -GameDir $game
    }
    "2" {
        if (Test-GameRunning) { Write-Err2 "먼저 게임을 완전히 끄세요"; return }
        $script = Join-Path $P.Steam "uninstall_emu.ps1"
        & powershell -NoProfile -ExecutionPolicy Bypass -File $script -GameDir $game
    }
    default { Write-Info "돌아갑니다" }
}
