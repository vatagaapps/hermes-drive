$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if (!(Test-Path "$env:SystemRoot\System32\OpenSSH\ssh-keyscan.exe")) {
    Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0
}
if (!(Test-Path "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe")) {
    choco install innosetup -y --no-progress
}
$msi = "$env:RUNNER_TEMP\winfsp.msi"
Invoke-WebRequest 'https://github.com/winfsp/winfsp/releases/download/v2.2/winfsp-2.2.26323.msi' -OutFile $msi
if ((Get-FileHash $msi).Hash -ne '36ce01f9eedbbe6842b7fb4bedc79d7d4f71983e8aceb6877b46a07b331c7e19') { throw 'WinFsp checksum mismatch' }
$setup = Start-Process msiexec.exe -ArgumentList "/i `"$msi`" /qn /norestart" -Wait -PassThru
if ($setup.ExitCode -ne 0) { throw "WinFsp installation failed: $($setup.ExitCode)" }
python -m pip install -r requirements.txt pyinstaller==6.16.0 pillow
