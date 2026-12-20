# 安全切换服务桩模式：online（转发+录制） / offline（纯本地回放）
# 关键保护：游戏进程在跑时拒绝切换，避免掐断正在使用的连接池（会报 S9052）
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File _b\tools\switch_mode.ps1 online
#   powershell -ExecutionPolicy Bypass -File _b\tools\switch_mode.ps1 offline
#   powershell -ExecutionPolicy Bypass -File _b\tools\switch_mode.ps1 status
#   powershell -ExecutionPolicy Bypass -File _b\tools\switch_mode.ps1 online -Force

param(
    [Parameter(Position = 0)][string]$Mode = "status",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$B = Split-Path $PSScriptRoot -Parent          # _b
$server = Join-Path $B "stub\stub_server.py"
$out = Join-Path $B "logs\server.out"
$err = Join-Path $B "logs\server.err"

function Get-StubPid {
    $c = Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return $c.OwningProcess }
    return $null
}

function Get-GameRunning {
    return [bool](Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue)
}

function Stop-Stub {
    $stubPid = Get-StubPid
    if ($stubPid) {
        Stop-Process -Id $stubPid -Force -ErrorAction SilentlyContinue
        Write-Host ("  已停止桩进程 PID " + $stubPid)
        Start-Sleep -Seconds 2
    }
}

function Start-Stub([string]$m) {
    $stubArgs = @(('"' + $server + '"'), "--port", "443")
    if ($m -eq "online") { $stubArgs += "--upstream-live" }
    New-Item -ItemType Directory -Force -Path (Split-Path $out -Parent) | Out-Null
    $proc = Start-Process -FilePath "python" -ArgumentList $stubArgs -WindowStyle Hidden `
         -RedirectStandardOutput $out -RedirectStandardError $err -PassThru
    Start-Sleep -Seconds 3
    Write-Host ("  已启动 (" + $m + ") PID " + $proc.Id)
}

switch ($Mode.ToLower()) {
    "status" {
        $sp = Get-StubPid
        $gr = Get-GameRunning
        Write-Host ("桩进程    : " + $(if ($sp) { "运行中 PID $sp" } else { "未运行" }))
        Write-Host ("游戏进程  : " + $(if ($gr) { "运行中（切换会被拒绝，除非加 -Force）" } else { "未运行" }))
        if (Test-Path $out) {
            $last = Get-Content $out -Tail 40 | Select-String -Pattern "upstream  :" | Select-Object -Last 1
            if ($last) { Write-Host ("当前模式  : " + $last.Line.Trim()) }
        }
    }
    "online" {
        if ((Get-GameRunning) -and (-not $Force)) {
            Write-Host "游戏正在运行，切换会掐断连接池（曾导致 S9052）。" -ForegroundColor Yellow
            Write-Host "请先完全退出游戏，或加 -Force 强制切换。" -ForegroundColor Yellow
            exit 2
        }
        Write-Host "切换到 ONLINE（转发+录制真实服务器）" -ForegroundColor Cyan
        Stop-Stub
        Start-Stub "online"
        Get-Content $out -Tail 3 -ErrorAction SilentlyContinue
    }
    "offline" {
        if ((Get-GameRunning) -and (-not $Force)) {
            Write-Host "游戏正在运行，切换会掐断连接池（曾导致 S9052）。" -ForegroundColor Yellow
            Write-Host "请先完全退出游戏，或加 -Force 强制切换。" -ForegroundColor Yellow
            exit 2
        }
        Write-Host "切换到 OFFLINE（纯本地回放 routes.json）" -ForegroundColor Cyan
        Stop-Stub
        Start-Stub "offline"
        Get-Content $out -Tail 3 -ErrorAction SilentlyContinue
    }
    default {
        Write-Host "用法: switch_mode.ps1 [status|online|offline] [-Force]"
    }
}
