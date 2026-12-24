# Silent install, update and uninstall in a test folder. No windows open. Needs no administrator.
param([string]$Dir = "$env:TEMP\rde-install-test")
$setup = Get-ChildItem "$PSScriptRoot\..\release\*Setup.exe" | Select-Object -First 1 -ExpandProperty FullName
$fail = 0
function Check($what, $ok) { if ($ok) { "ok    $what" } else { "FAIL  $what"; $script:fail++ } }
function Setup($exe, $extra) { (Start-Process -FilePath $exe -ArgumentList (@('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CURRENTUSER', "/DIR=`"$Dir`"") + $extra) -Wait -PassThru).ExitCode }
$menu = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Resume Details Extractor.lnk"

$t = Measure-Command { $code = Setup $setup @() }
Check "install finishes ($([int]$t.TotalSeconds) s, code $code)" ($code -eq 0)
Check 'program is there' (Test-Path "$Dir\ResumeDetailsExtractor.exe")
Check 'model is there and complete' ((Get-Item "$Dir\models\*.gguf" -ErrorAction SilentlyContinue).Length -eq (Get-Item "$PSScriptRoot\..\release\*.gguf").Length)
Check 'licences and guide are there' ((Test-Path "$Dir\licences\LICENCES.txt") -and (Test-Path "$Dir\User guide.txt"))
Check 'Start Menu entry' (Test-Path $menu)

# Update: a stale library must go, and an update without the model file beside it must keep the model already installed.
Set-Content "$Dir\_internal\stale.dll" 'old'
$alone = Join-Path $env:TEMP 'rde-setup-alone'; New-Item -ItemType Directory -Force $alone | Out-Null
Copy-Item $setup "$alone\Setup.exe"
$code = Setup "$alone\Setup.exe" @()
Check "update without the model beside it (code $code)" ($code -eq 0)
Check 'stale file removed by update' (-not (Test-Path "$Dir\_internal\stale.dll"))
Check 'model kept by update' (Test-Path "$Dir\models\*.gguf")

$un = (Start-Process -FilePath "$Dir\unins000.exe" -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru).ExitCode
Start-Sleep 3
Check "uninstall finishes (code $un)" ($un -eq 0)
Check 'program folder removed' (-not (Test-Path "$Dir\ResumeDetailsExtractor.exe"))
Check 'model removed' (-not (Test-Path "$Dir\models"))
Check 'Start Menu entry removed' (-not (Test-Path $menu))

$code = Setup "$alone\Setup.exe" @()
Check "first install without the model file is refused (code $code)" ($code -ne 0 -and -not (Test-Path "$Dir\ResumeDetailsExtractor.exe"))
Remove-Item -Recurse -Force $alone
if ($fail) { "$fail FAILED"; exit 1 } else { 'INSTALLER OK' }
