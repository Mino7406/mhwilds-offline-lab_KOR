param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "Steam 伪装（Goldberg 模拟层）"

$game = Get-GameDir -Override $GameDir -Interactive
if (-not $game) { Write-Err2 "找不到游戏目录"; return }

$payload  = Join-Path $P.Steam "payload\steam_api64.dll"
$manifest = Join-Path $P.Steam "install_manifest.json"
$origBak  = Join-Path $game "steam_api64.dll.orig"

$installed = Test-Path $manifest
$ready     = Test-Path $payload

Write-Info ("游戏目录   : " + $game)
Write-Info ("模拟层载荷 : " + $(if ($ready) { "就绪" } else { "缺失" }))
Write-Info ("当前状态   : " + $(if ($installed) { "已安装" } else { "未安装" }))
Write-Info ("原 DLL 备份: " + $(if (Test-Path $origBak) { "存在" } else { "无" }))

if (-not $ready -and -not $installed) {
    Write-Warn2 ""
    Write-Warn2 "缺少模拟层 DLL。请下载 Goldberg 后放到："
    Write-Info  ("    " + $payload)
    Write-Info  ""
    Write-Info  "  下载地址（任选其一）："
    Write-Info  "    https://github.com/alex47exe/gse_fork/releases"
    Write-Info  "    https://github.com/metrixmedia/SteamEmulator/releases"
    Write-Info  ""
    Write-Info  "  取 release/regular/x64/steam_api64.dll（标准版，别用 experimental）"
    return
}

Write-Info ""
Write-Info "  用途：官方关服后 Steam 可能不再允许启动该 App，"
Write-Info "        安装模拟层后可以不启动 Steam 直接运行 exe。"
Write-Info ""
Write-Info "  [1] 安装模拟层"
Write-Info "  [2] 卸载模拟层（恢复原 DLL）"
Write-Info "  [0] 返回"
Write-Info ""
$sel = Read-Host "  请选择"

switch ($sel) {
    "1" {
        if (Test-GameRunning) { Write-Err2 "请先完全退出游戏"; return }
        if (Get-Process steam -ErrorAction SilentlyContinue) {
            Write-Warn2 "Steam 正在运行，会占用 steam_api64.dll"
            $yn = Read-Host "  已退出 Steam 了吗？(y/n)"
            if ($yn -ne "y") { Write-Info "已取消"; return }
        }
        $script = Join-Path $P.Steam "install_emu.ps1"
        & powershell -NoProfile -ExecutionPolicy Bypass -File $script -GameDir $game
    }
    "2" {
        if (Test-GameRunning) { Write-Err2 "请先完全退出游戏"; return }
        $script = Join-Path $P.Steam "uninstall_emu.ps1"
        & powershell -NoProfile -ExecutionPolicy Bypass -File $script -GameDir $game
    }
    default { Write-Info "已返回" }
}
