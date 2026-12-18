<#
One-step install of CTML on a 64-bit Windows 10/11 PC.
Run from an ELEVATED PowerShell, signed in as the (administrator) account that will use the app:
    powershell -ExecutionPolicy Bypass -File .\setup.ps1
It creates .venv, installs the packages in requirements.txt from PyPI, installs the virtual
display driver and creates the shortcuts. Safe to re-run. It installs neither Python nor
Apple's software. Keep this folder where it is: the shortcuts point into it.
#>
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this from an elevated (Administrator) PowerShell.'
}
if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'Only 64-bit x86 Windows is supported (the driver is x64).' }
Get-ChildItem $here -Recurse -File | Unblock-File   # clear the "downloaded file" mark

$venvPython = Join-Path $here '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    $py = Get-Command py, python -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $py) { throw 'Python 3.10 or newer is required: install it from python.org, then run this again.' }
    & $py.Source -m venv (Join-Path $here '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment (is Python really installed?).' }
}
& $venvPython -c 'import sys; sys.exit(sys.version_info < (3, 10))'
if ($LASTEXITCODE -ne 0) { throw 'Python 3.10 or newer is required. Delete .venv and run again with a newer Python.' }
& $venvPython -m pip install -r (Join-Path $here 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Installing Python packages failed.' }
Push-Location $here; & $venvPython -m unittest; $code = $LASTEXITCODE; Pop-Location
if ($code -ne 0) { throw 'Tests failed.' }

& (Join-Path $here 'drivers\install-vdd.ps1')
& (Join-Path $here 'make-shortcuts.ps1')

$tcp = New-Object Net.Sockets.TcpClient
try { $tcp.Connect('127.0.0.1', 27015) }
catch { Write-Warning "Apple's device service is not answering. Install 'Apple Devices' (Microsoft Store) or iTunes before using the app." }
finally { $tcp.Close() }
Write-Host 'Setup finished. Start "CTML" from the Desktop.'
