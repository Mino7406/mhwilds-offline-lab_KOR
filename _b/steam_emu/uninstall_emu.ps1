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

# 지금 DLL 이 밸브가 서명한 것이면 스팀이 이미 새 판이나 원본을 넣은 것이다. 옛 백업으로 덮지 않는다.
$sig = Get-AuthenticodeSignature -LiteralPath $dll -ErrorAction SilentlyContinue
if ($sig -and $sig.SignerCertificate -and $sig.SignerCertificate.Subject -like "*Valve*") {
    Write-Host (Tr "  지금 steam_api64.dll 이 이미 스팀의 것이라 그대로 둡니다" "  The current steam_api64.dll is already Steam's own, leaving it") -ForegroundColor Green
} else {
    Copy-Item -LiteralPath $bak -Destination $dll -Force
    Write-Host ((Tr "  원본 DLL 복원 -> " "  Restoring original DLL -> ") + $dll) -ForegroundColor Green
}
Remove-Item -LiteralPath $bak -Force      # 남겨 두면 다음에 또 덮어쓴다
# 에뮬레이터 설치가 만든 steam_appid.txt (3065170)
$appid = Join-Path $GameDir "steam_appid.txt"
if ((Test-Path -LiteralPath $appid) -and ([IO.File]::ReadAllText($appid)).Trim() -eq "3065170") { Remove-Item -LiteralPath $appid -Force }
Remove-Item -LiteralPath (Join-Path $here "install_manifest.json") -Force -ErrorAction SilentlyContinue

if (-not $KeepSettings) {
    $settings = Join-Path $GameDir "steam_settings"
    if (Test-Path $settings) {
        Remove-Item $settings -Recurse -Force
        Write-Host ((Tr "  에뮬레이터 설정 지움: " "  Removed emulator settings: ") + $settings)
    }
}

Write-Host (Tr "완료. 이제 게임이 원래 steam_api64.dll 을 씁니다 (스팀을 켜야 함)." "Done. The game now uses the original steam_api64.dll (Steam must be running).") -ForegroundColor Green
