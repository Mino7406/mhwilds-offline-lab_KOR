# 把本地 CA 装进「当前用户」的根证书存储（游戏用 Windows 证书链校验时生效）
# 用户级 Root 存储的写入不需要管理员权限
$ErrorActionPreference = "Stop"

$caPath = Join-Path (Split-Path $PSScriptRoot -Parent) "certs\ca\rootCA.crt"

if (-not (Test-Path $caPath)) {
    Write-Host ("인증서 파일이 없습니다: " + $caPath + "`n먼저 메뉴 [1] 설치를 하세요") -ForegroundColor Red
    exit 1
}

Write-Host ("인증서 등록 -> " + $caPath)
certutil -addstore -user Root $caPath
if ($LASTEXITCODE -ne 0) {
    Write-Host "인증서 등록이 실패했을 수 있습니다 (보안 경고 창에서 '예'를 눌렀나요?)" -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "`n등록된 이 도구의 인증서:" -ForegroundColor Green
$certs = Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -like "*MHWilds Beta Offline*" }
foreach ($c in $certs) {
    Write-Host ("  {0}  {1}  {2}" -f $c.Thumbprint, $c.Subject, $c.NotAfter)
}

