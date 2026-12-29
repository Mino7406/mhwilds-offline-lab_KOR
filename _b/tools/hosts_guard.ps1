# hosts 守护：每 N 秒检查标记块，被其他程序（迅游/加速器/Steam）删掉就立刻恢复
# 必须以管理员身份运行（写 hosts 需要）
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File _b\tools\hosts_guard.ps1
#   powershell -ExecutionPolicy Bypass -File _b\tools\hosts_guard.ps1 -Interval 2
#   Ctrl-C 停止

param([int]$Interval = 3)

$ErrorActionPreference = "Continue"
function Tr([string]$ko, [string]$en) { $ko }
. (Join-Path $PSScriptRoot "hosts_file.ps1")   # $hostsPath, $marker, Add-HostsBlock ...

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$pr = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "需要管理员权限（写 hosts）。请右键以管理员身份运行 PowerShell 后再执行。" -ForegroundColor Red
    exit 1
}

function Restore-Block {
    Write-HostsText (Add-HostsBlock (Read-HostsText) "127.0.0.1")
    ipconfig /flushdns | Out-Null
}

Write-Host ("hosts 守护已启动，间隔 " + $Interval + " 秒，Ctrl-C 停止") -ForegroundColor Cyan
$fixed = 0
while ($true) {
    try {
        $content = Get-Content $hostsPath -Raw -ErrorAction SilentlyContinue
        if ($null -eq $content -or $content -notmatch [regex]::Escape($marker)) {
            Restore-Block
            $fixed++
            $ts = Get-Date -Format "HH:mm:ss"
            Write-Host ("[" + $ts + "] hosts 被重置 -> 已恢复（第 " + $fixed + " 次）") -ForegroundColor Yellow
        }
    } catch {
        Write-Host ("检查失败: " + $_.Exception.Message) -ForegroundColor Red
    }
    Start-Sleep -Seconds $Interval
}
