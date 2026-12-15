# 安装 Goldberg Steam 模拟层（脱离 Steam 客户端启动）
# 用途：官方 OBT 关服 + Steam 不再允许启动时，让游戏以为自己在 Steam 环境里
#
# 前提：
#   1) 先把 Goldberg 的 steam_api64.dll 放到 payload\steam_api64.dll
#      （从 https://github.com/alex47exe/gse_fork 或 metrixmedia/SteamEmulator 的 release 解压）
#   2) 完全退出游戏 和 Steam 客户端（DLL 被占用时无法替换）
#
# 用法（管理员 PowerShell）：
#   powershell -ExecutionPolicy Bypass -File _b\steam_emu\install_emu.ps1
#   powershell -ExecutionPolicy Bypass -File _b\steam_emu\install_emu.ps1 -GameDir "E:\...\MonsterHunterWildsBetatest"

param(
    [string]$GameDir = "<GAME_DIR>",
    [string]$AppId = "3065170",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$dll  = Join-Path $GameDir "steam_api64.dll"
$bak  = Join-Path $GameDir "steam_api64.dll.orig"
$payload = Join-Path $here "payload\steam_api64.dll"

Write-Host "=== 스팀 에뮬레이터 (Goldberg) 설치 ===" -ForegroundColor Cyan
Write-Host ("  게임 폴더: " + $GameDir)
Write-Host ("  AppID   : " + $AppId)

# 1) 进程检查
if (Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue) {
    Write-Host "  게임이 켜져 있습니다. 먼저 완전히 끄세요." -ForegroundColor Red
    exit 2
}
if (Get-Process steam -ErrorAction SilentlyContinue) {
    Write-Host "  스팀이 켜져 있어서 steam_api64.dll 을 쓰고 있습니다." -ForegroundColor Yellow
    Write-Host "  스팀을 끄고 (작업 표시줄 아이콘 → 종료) 다시 하세요." -ForegroundColor Yellow
    if (-not $Force) { exit 2 }
}

# 2) 载荷检查
if (-not (Test-Path $payload)) {
    Write-Host ("  에뮬레이터 DLL 이 없습니다: " + $payload) -ForegroundColor Red
    Write-Host "  Goldberg release 에서 steam_api64.dll 을 꺼내 이 경로에 넣고 다시 하세요." -ForegroundColor Yellow
    exit 3
}

# 3) 备份原始 DLL（只备份一次，避免把模拟层覆盖到备份里）
if (-not (Test-Path $bak)) {
    Copy-Item $dll $bak -Force
    Write-Host ("  원본 DLL 백업 -> " + $bak) -ForegroundColor Green
} else {
    Write-Host ("  원본 DLL 백업이 이미 있음: " + $bak)
}

# 4) 替换
Copy-Item $payload $dll -Force
Write-Host ("  에뮬레이터 설치 -> " + $dll) -ForegroundColor Green

# 5) steam_appid.txt
$appidFile = Join-Path $GameDir "steam_appid.txt"
[System.IO.File]::WriteAllText($appidFile, $AppId, (New-Object System.Text.UTF8Encoding($false)))
Write-Host ("  만듦 " + $appidFile + " = " + $AppId)

# 6) steam_settings（模拟层的本地配置）
$settings = Join-Path $GameDir "steam_settings"
New-Item -ItemType Directory -Force -Path $settings | Out-Null

# 固定一个 SteamID，避免每次运行随机导致存档路径变化
$sid = "<STEAMID64>"     # 脱敏示例值，可改成任意合法 SteamID64
[System.IO.File]::WriteAllText((Join-Path $settings "force_steamid.txt"), $sid, (New-Object System.Text.UTF8Encoding($false)))
[System.IO.File]::WriteAllText((Join-Path $settings "force_account_name.txt"), "OfflineHunter", (New-Object System.Text.UTF8Encoding($false)))
[System.IO.File]::WriteAllText((Join-Path $settings "force_language.txt"), "schinese", (New-Object System.Text.UTF8Encoding($false)))
# 离线模式：不尝试联网
[System.IO.File]::WriteAllText((Join-Path $settings "offline.txt"), "1", (New-Object System.Text.UTF8Encoding($false)))
# 关闭 Steam Overlay，避免与 REFramework 的 D3D12 hook 冲突
[System.IO.File]::WriteAllText((Join-Path $settings "disable_overlay.txt"), "1", (New-Object System.Text.UTF8Encoding($false)))

Write-Host ("  설정 만듦: " + $settings)
Write-Host "    force_steamid.txt / force_account_name.txt / force_language.txt"
Write-Host "    offline.txt / disable_overlay.txt"

# 7) 安装清单
$manifest = @{
    installed_at = (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
    game_dir     = $GameDir
    app_id       = $AppId
    dll_backup   = $bak
    payload_from = $payload
} | ConvertTo-Json
[System.IO.File]::WriteAllText((Join-Path $here "install_manifest.json"), $manifest, (New-Object System.Text.UTF8Encoding($false)))

Write-Host "`n완료. 이제 스팀 없이 바로 실행할 수 있습니다:" -ForegroundColor Green
Write-Host ("  " + (Join-Path $GameDir "MonsterHunterWilds.exe"))
Write-Host "`n되돌리기: powershell -ExecutionPolicy Bypass -File `"$here\uninstall_emu.ps1`"" -ForegroundColor DarkGray
