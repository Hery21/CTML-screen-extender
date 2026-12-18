<#
Removes what install-vdd.ps1 added: the virtual display device(s) and the MttVDD driver package.
Leaves C:\VirtualDisplayDriver (settings and backups) in place; delete it by hand if you want.

Run from an ELEVATED PowerShell:
    powershell -ExecutionPolicy Bypass -File .\drivers\uninstall-vdd.ps1
#>
$ErrorActionPreference = 'Stop'

$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this from an elevated (Administrator) PowerShell.'
}

foreach ($t in 'XDisplayFastHost-VddOn', 'XDisplayFastHost-VddOff') {
    if (Get-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $t -Confirm:$false
        Write-Host "Removed task $t"
    }
}

$devices = Get-PnpDevice -ErrorAction SilentlyContinue | Where-Object { $_.HardwareID -contains 'Root\MttVDD' }
foreach ($d in $devices) {
    Write-Host "Removing device $($d.InstanceId)"
    pnputil /remove-device $d.InstanceId | Out-Host
}
if (-not $devices) { Write-Host 'No virtual display device found.' }

$packages = Get-WindowsDriver -Online | Where-Object { $_.OriginalFileName -like '*\mttvdd.inf' }
foreach ($p in $packages) {
    Write-Host "Deleting driver package $($p.Driver) (version $($p.Version))"
    pnputil /delete-driver $p.Driver /uninstall /force | Out-Host
}
if (-not $packages) { Write-Host 'No MttVDD driver package found.' }
Write-Host 'Done.'
