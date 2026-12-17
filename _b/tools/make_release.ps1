# (관리자용) 새 릴리즈 만들기: VERSION 갱신 -> 커밋 -> 태그 -> ZIP -> GitHub 릴리즈
# 사용자 PC의 Start.cmd 는 이 릴리즈를 보고 "새 버전" 알림을 띄우고 [8] 로 받는다.
#
#   powershell -ExecutionPolicy Bypass -File _b\tools\make_release.ps1 -Version 1.1.0 -Notes "바뀐 점"
#   (-Notes 를 빼면 커밋 목록으로 자동 작성)
#   릴리즈 설명은 고친 점들(새 버전이 맨 위)을 모아 두고, 그 아래 README 안내(CAUTION), 그 아래 1.0.0 설명을 둔다.
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [string]$Notes
)
$ErrorActionPreference = "Stop"
# gh·git 출력(한글 릴리즈 설명)을 UTF-8 로 읽는다. 안 하면 cp949 로 읽혀 이전 설명이 깨진다
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Set-Location $root

$v = $null
if (-not [version]::TryParse($Version, [ref]$v)) { throw "버전 형식이 아닙니다: $Version (예: 1.1.0)" }
$tag = "v" + $Version
if (git status --porcelain) { throw "커밋하지 않은 변경이 있습니다. 먼저 정리하세요." }
if (git tag -l $tag) { throw "$tag 태그가 이미 있습니다" }
$cur = [version](([System.IO.File]::ReadAllText((Join-Path $root "VERSION"))).Trim())
if ($v -lt $cur) { throw "새 버전($Version)이 지금 버전($cur)보다 작습니다" }

[System.IO.File]::WriteAllText((Join-Path $root "VERSION"), $Version)
git add VERSION
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { git commit -m "release: $tag" }
git tag -a $tag -m $tag

$zip = Join-Path $env:TEMP ("mhwilds-offline-lab_KOR-" + $tag + ".zip")
git archive --format=zip --prefix=mhwilds-offline-lab/ -o $zip $tag
git push origin HEAD
git push origin $tag

# 릴리즈 설명은 누적: 새 버전의 고친 점을 맨 위에, 그 아래에 이전 릴리즈 설명을 그대로 붙인다
$prevBody = ""
try { $prevBody = (gh release view --json body --jq .body 2>$null) -join "`n" } catch { }
if (-not $Notes) { $Notes = (git log --format="- %s" ("v" + $cur) + "..HEAD" 2>$null | Where-Object { $_ -notmatch '^- release:' }) -join "`n" }
# 순서: 고친 점들(새 버전 -> 이전 버전들, "## v... 고친 점" 끼리 모아서) -> 고정 안내(README 를 읽어 달라는 "> [!CAUTION]" 문단) -> --- -> 나머지(1.0.0 설명)
# 고정 안내는 이전 설명 어디에 있든 떼어 내서, 고친 점들 바로 아래에 다시 둔다
$pinned = ""
$rest = $prevBody.Replace("`r`n", "`n").Trim()
$m = [regex]::Match($rest, '(?m)^> \[!CAUTION\][^\n]*(\n>[^\n]*)*')
if ($m.Success) {
    $pinned = $m.Value.Trim()
    $rest = $rest.Remove($m.Index, $m.Length)
}
# 이전 설명을 --- 로 나눠, "## v... 고친 점" 으로 시작하는 조각은 고친 점 묶음으로, 나머지는 아래로
$fixes = @("## " + $tag + " 고친 점`n" + $Notes.Trim())
$others = @()
foreach ($part in ($rest -split '(?m)^---\s*$')) {
    $p = $part.Trim()
    if (-not $p) { continue }
    if ($p -match '^## v[0-9.]+ 고친 점') { $fixes += $p } else { $others += $p }
}
$body = ($fixes -join "`n`n---`n`n")
if ($pinned) { $body += "`n`n" + $pinned }
if ($others) { $body += "`n`n---`n`n" + ($others -join "`n`n---`n`n") }
$nf = Join-Path $env:TEMP ("release_notes_" + $tag + ".md")
[System.IO.File]::WriteAllText($nf, $body, (New-Object System.Text.UTF8Encoding($false)))
gh release create $tag $zip --title $tag --notes-file $nf
Remove-Item -LiteralPath $nf -ErrorAction SilentlyContinue
Write-Host ("릴리즈 완료: " + $tag) -ForegroundColor Green
