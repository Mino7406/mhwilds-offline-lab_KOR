# 卸载 Goldberg Steam 模拟层，恢复原始 steam_api64.dll
#
# 用法（管理员 PowerShell）：
#   powershell -ExecutionPolicy Bypass -File _b\steam_emu\uninstall_emu.ps1

param(
    [string]$GameDir = "<GAME_DIR>",
    [switch]$KeepSettings
)

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$dll  = Join-Path $GameDir "steam_api64.dll"
$bak  = Join-Path $GameDir "steam_api64.dll.orig"

Write-Host "=== 스팀 에뮬레이터 (Goldberg) 제거 ===" -ForegroundColor Cyan

if (Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue) {
    Write-Host "  게임이 켜져 있습니다. 먼저 완전히 끄세요." -ForegroundColor Red
    exit 2
}

if (-not (Test-Path $bak)) {
    Write-Host ("  원본 DLL 백업이 없습니다: " + $bak) -ForegroundColor Red
    Write-Host "  에뮬레이터를 설치한 적이 없거나 백업이 지워졌습니다." -ForegroundColor Yellow
    exit 3
}

Copy-Item $bak $dll -Force
Write-Host ("  원본 DLL 복원 -> " + $dll) -ForegroundColor Green

if (-not $KeepSettings) {
    $settings = Join-Path $GameDir "steam_settings"
    if (Test-Path $settings) {
        Remove-Item $settings -Recurse -Force
        Write-Host ("  에뮬레이터 설정 지움: " + $settings)
    }
}

Write-Host "완료. 이제 게임이 원래 steam_api64.dll 을 씁니다 (스팀을 켜야 함)." -ForegroundColor Green
