<#
Builds dist\CTML-Setup.exe. Needs, on this PC only:
  .venv with requirements.txt and pyinstaller==6.22.3
  Inno Setup 7 in tools\inno
#>
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $MyInvocation.MyCommand.Path)
$py = '.venv\Scripts\python.exe'

function Invoke-Step($what, $block) { & $block; if ($LASTEXITCODE -ne 0) { throw "$what failed ($LASTEXITCODE)" } }

Invoke-Step 'tests' { & $py -m unittest }
Invoke-Step 'icon' { & $py app_icon.py }
# unused by the app; --check below fails the build if one of these turns out to be needed
$exclude = 'PIL._avif', 'PIL._imagingft', 'PIL._imagingcms', 'ssl', '_ssl', '_hashlib',
           '_zstd', '_decimal', 'unicodedata', 'comtypes.test', 'numpy.testing', 'numpy.f2py' |
           ForEach-Object { "--exclude-module=$_" }
Invoke-Step 'PyInstaller' {
    & $py -m PyInstaller --noconfirm --clean --windowed --log-level WARN `
        --name CTML --icon "$PWD\app.ico" --paths "$PWD\vendor\hashi\python" `
        --add-data "$PWD\CTML-icon.webp;." `
        --collect-submodules dxcam --collect-submodules comtypes @exclude `
        --distpath build\app --workpath build\work --specpath build xdisplay_tray.pyw
}
# the packaged exe must be able to capture a frame by itself
$check = Start-Process build\app\CTML\CTML.exe -ArgumentList '--check' -Wait -PassThru
if ($check.ExitCode -ne 0) { throw "packaged app failed its check; see %LOCALAPPDATA%\iDeviceScreenExtender\check.log" }
Invoke-Step 'Inno Setup' { & tools\inno\ISCC.exe /Qp installer.iss }
Get-Item dist\CTML-Setup.exe | ForEach-Object { "{0} ({1:N1} MB)" -f $_.FullName, ($_.Length / 1MB) }
