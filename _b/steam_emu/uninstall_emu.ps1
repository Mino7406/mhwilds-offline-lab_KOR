# 卸载 Goldberg Steam 模拟层，恢复原始 steam_api64.dll
#
# 用法（管理员 PowerShell）：
#   powershell -ExecutionPolicy Bypass -File _b\steam_emu\uninstall_emu.ps1

param(
    [string]$GameDir = "<GAME_DIR>",
    [switch]$KeepSettings
)

# 화면 문구 언어 (한국어 / English): KIT_LANG 환경 변수, 없으면 _b\lang.txt
$script:KitLang = "ko"
try {
    if ($env:KIT_LANG) { $script:KitLang = $env:KIT_LANG.Trim().ToLower() }
    else {
        $kitLangFile = Join-Path (Split-Path $PSScriptRoot -Parent) "lang.txt"
        if (Test-Path -LiteralPath $kitLangFile) { $script:KitLang = ([IO.File]::ReadAllText($kitLangFile)).Trim().ToLower() }
    }
} catch { }
function Tr([string]$ko, [string]$en) { if ($script:KitLang -eq "en") { $en } else { $ko } }

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$dll  = Join-Path $GameDir "steam_api64.dll"
$bak  = Join-Path $GameDir "steam_api64.dll.orig"

Write-Host (Tr "=== 스팀 에뮬레이터 (Goldberg) 제거 ===" "=== Remove Steam emulator (Goldberg) ===") -ForegroundColor Cyan

if (Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue) {
    Write-Host (Tr "  게임이 켜져 있습니다. 먼저 완전히 끄세요." "  The game is running. Close it completely first.") -ForegroundColor Red
    exit 2
}

if (-not (Test-Path $bak)) {
    Write-Host ((Tr "  원본 DLL 백업이 없습니다: " "  No original DLL backup: ") + $bak) -ForegroundColor Red
    Write-Host (Tr "  에뮬레이터를 설치한 적이 없거나 백업이 지워졌습니다." "  The emulator was never installed or the backup was deleted.") -ForegroundColor Yellow
    exit 3
}

Copy-Item $bak $dll -Force
Write-Host ((Tr "  원본 DLL 복원 -> " "  Restoring original DLL -> ") + $dll) -ForegroundColor Green

if (-not $KeepSettings) {
    $settings = Join-Path $GameDir "steam_settings"
    if (Test-Path $settings) {
        Remove-Item $settings -Recurse -Force
        Write-Host ((Tr "  에뮬레이터 설정 지움: " "  Removed emulator settings: ") + $settings)
    }
}

Write-Host (Tr "완료. 이제 게임이 원래 steam_api64.dll 을 씁니다 (스팀을 켜야 함)." "Done. The game now uses the original steam_api64.dll (Steam must be running).") -ForegroundColor Green
