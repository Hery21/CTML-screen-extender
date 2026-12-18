<#
Creates "CTML" shortcuts on the Desktop and in the Start menu that launch the
tray program without a console window. No admin needed. Delete the two .lnk files to undo.
    powershell -ExecutionPolicy Bypass -File .\make-shortcuts.ps1
#>
$ErrorActionPreference = 'Stop'
$here    = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonw = Join-Path $here '.venv\Scripts\pythonw.exe'
$script  = Join-Path $here 'xdisplay_tray.pyw'
foreach ($f in $pythonw, $script) { if (-not (Test-Path $f)) { throw "missing: $f" } }

& (Join-Path $here '.venv\Scripts\python.exe') (Join-Path $here 'app_icon.py') | Out-Null  # writes app.ico

$shell = New-Object -ComObject WScript.Shell
foreach ($dir in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) {
    Remove-Item (Join-Path $dir 'XDisplay Fast Host.lnk'), (Join-Path $dir 'iDevice Screen Extender.lnk') -ErrorAction SilentlyContinue  # old names
    $lnk = $shell.CreateShortcut((Join-Path $dir 'CTML.lnk'))
    $lnk.TargetPath       = $pythonw
    $lnk.Arguments        = "`"$script`""
    $lnk.WorkingDirectory = $here
    $lnk.Description      = 'Extend this PC onto the device running Splashtop Wired XDisplay'
    $lnk.IconLocation     = (Join-Path $here 'app.ico')
    $lnk.Save()
    Write-Host "Created $($lnk.FullName)"
}
