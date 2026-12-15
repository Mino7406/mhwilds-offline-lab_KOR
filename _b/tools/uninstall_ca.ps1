# 从当前用户根证书存储移除本地 CA
# 用户级存储的增删都不需要管理员权限
$ErrorActionPreference = "Stop"

$certs = Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -like "*MHWilds Beta Offline*" }
if (-not $certs) {
    Write-Host "没有找到本 CA。" -ForegroundColor Yellow
    exit 0
}

foreach ($c in $certs) {
    Write-Host ("移除 {0}  {1}" -f $c.Thumbprint, $c.Subject)
    $store = New-Object System.Security.Cryptography.X509Certificates.X509Store("Root", "CurrentUser")
    $store.Open("ReadWrite")
    $store.Remove($c)
    $store.Close()
}
Write-Host "完成。" -ForegroundColor Green
