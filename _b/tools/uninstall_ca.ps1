# 从当前用户根证书存储移除本地 CA
# 현재 사용자 저장소라 관리자 권한은 필요 없다 (지울 때 윈도우 확인 창이 뜸)
$ErrorActionPreference = "Stop"


$certs = Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -like "*MHWilds Beta Offline*" }
if (-not $certs) {
    Write-Host "이 도구의 인증서가 없습니다." -ForegroundColor Yellow
    exit 0
}

foreach ($c in $certs) {
    Write-Host ("지우기 {0}  {1}" -f $c.Thumbprint, $c.Subject)
    $store = New-Object System.Security.Cryptography.X509Certificates.X509Store("Root", "CurrentUser")
    $store.Open("ReadWrite")
    $store.Remove($c)
    $store.Close()
}
Write-Host "완료." -ForegroundColor Green
