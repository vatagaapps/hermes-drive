param([string]$Tag = 'v0.5.0')
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if ($Tag -notmatch '^v[0-9]+\.[0-9]+\.[0-9]+$') { throw 'Invalid tag' }
Set-Location "$PSScriptRoot\.."
$version = $Tag.Substring(1)
$base = "Hermes-Drive-$Tag-windows-x64"
$out = "$PWD\dist\windows"
New-Item -Force -ItemType Directory -Path build,$out | Out-Null
$zip = 'rclone-v1.70.3-windows-amd64'
Invoke-WebRequest "https://github.com/rclone/rclone/releases/download/v1.70.3/$zip.zip" -OutFile build\rclone.zip
if ((Get-FileHash build\rclone.zip).Hash -ne '1c75923b4d3f0b3d1faf16447a442b5aaed0cfc32997b3381eb96fd087603a30') { throw 'rclone checksum mismatch' }
Expand-Archive build\rclone.zip build -Force
$env:PATH = "$PWD\build\$zip;$env:PATH"
$env:PYTHONUTF8 = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
python -m unittest test_drive test_language test_profiles test_fuse test_windows_browser test_cloud
python make_icon.py
python -c "from PIL import Image; Image.open('build/Hermes.iconset/icon_512x512.png').save('build/Hermes.ico')"
$pythonHome = python -c 'import sys; print(sys.base_prefix)'
Copy-Item "$pythonHome\LICENSE.txt" build\Python.txt
python -m PyInstaller --noconfirm --windowed --name 'Hermes Drive' --icon build\Hermes.ico `
  --add-binary "build\$zip\rclone.exe;." --add-data 'locales;locales' --add-data 'licenses;licenses' `
  --add-data 'LICENSE;licenses' --add-data 'build\Python.txt;licenses' main.py
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $iscc)) { $iscc = (Get-Command ISCC.exe).Source }
& $iscc "/DVersion=$version" windows\setup.iss
Compress-Archive -Path 'dist\Hermes Drive' -DestinationPath "$out\$base-portable.zip" -Force
Expand-Archive "$out\$base-portable.zip" build\portable -Force
function Test-HermesLaunch([string]$Dir) {
    & "$Dir\_internal\rclone.exe" version
    $child = Start-Process -FilePath "$Dir\Hermes Drive.exe" -ArgumentList '--smoke-test' -PassThru
    if (!$child.WaitForExit(30000)) { $child.Kill(); throw 'Startup timeout' }
    if ($child.ExitCode -ne 0) { throw "App failed: $($child.ExitCode)" }
}
Test-HermesLaunch "$PWD\build\portable\Hermes Drive"
if ($env:GITHUB_ACTIONS -eq 'true') {
    $testDir = "$env:RUNNER_TEMP\Hermes Drive Test"
    $setup = Start-Process "$out\$base-setup.exe" -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$testDir`"" -Wait -PassThru
    if ($setup.ExitCode -ne 0) { throw 'Setup failed' }
    Test-HermesLaunch $testDir
    $uninstall = Start-Process "$testDir\unins000.exe" -ArgumentList '/VERYSILENT /NORESTART' -Wait -PassThru
    if ($uninstall.ExitCode -ne 0) { throw 'Uninstall failed' }
}
$lines = foreach ($name in "$base-setup.exe","$base-portable.zip") {
    $line = (Get-FileHash "$out\$name").Hash.ToLowerInvariant() + '  ' + $name
    [IO.File]::WriteAllText("$out\$name.sha256", $line + "`n")
    $line
}
[IO.File]::WriteAllText("$out\SHA256SUMS", ($lines -join "`n") + "`n")
