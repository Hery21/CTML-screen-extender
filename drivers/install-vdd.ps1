<#
Installs the open-source Virtual Display Driver (MIT, github.com/VirtualDrivers/Virtual-Display-Driver,
release 26.12.3) so Windows gets one virtual monitor the fast host can stream to the device.

Run from an ELEVATED PowerShell:
    powershell -ExecutionPolicy Bypass -File .\drivers\install-vdd.ps1

Safe to re-run: it reuses an existing device instead of adding a second monitor.
Re-run it after editing vdd_settings.xml to apply new resolutions/refresh rates.
Undo with uninstall-vdd.ps1 in this folder.
#>
$ErrorActionPreference = 'Stop'

$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this from an elevated (Administrator) PowerShell.'
}

$here     = Split-Path -Parent $MyInvocation.MyCommand.Path
$inf      = Join-Path $here 'vdd-26.12.3\extracted\MttVDD.inf'
$settings = Join-Path $here 'vdd_settings.xml'
$hwid     = 'Root\MttVDD'
$cfgDir   = 'C:\VirtualDisplayDriver'   # where MttVDD.dll reads vdd_settings.xml by default

foreach ($f in $inf, $settings) { if (-not (Test-Path $f)) { throw "missing: $f" } }
foreach ($f in 'MttVDD.cat', 'MttVDD.dll') {
    $sig = Get-AuthenticodeSignature (Join-Path (Split-Path $inf) $f)
    if ($sig.Status -ne 'Valid') { throw "$f signature is $($sig.Status); refusing to install." }
}

# 1) Settings first, so the driver reads the device's resolution when it starts.
New-Item -ItemType Directory -Force $cfgDir | Out-Null
$dest = Join-Path $cfgDir 'vdd_settings.xml'
if (Test-Path $dest) {
    $backup = "$dest.bak-$(Get-Date -Format yyyyMMdd-HHmmss)"
    Copy-Item $dest $backup
    Write-Host "Backed up existing settings to $backup"
}
Copy-Item $settings $dest -Force
Write-Host "Settings written to $dest"

# 2) The driver binds to a root-enumerated device that doesn't exist yet. pnputil can't create
#    one, so do what devcon does: create the node, register it, then bind the driver.
Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
public static class VddSetup {
    [StructLayout(LayoutKind.Sequential)]
    public struct SP_DEVINFO_DATA { public int cbSize; public Guid ClassGuid; public int DevInst; public IntPtr Reserved; }
    [DllImport("setupapi.dll", SetLastError = true)]
    static extern IntPtr SetupDiCreateDeviceInfoList(ref Guid classGuid, IntPtr hwnd);
    [DllImport("setupapi.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool SetupDiCreateDeviceInfoW(IntPtr set, string className, ref Guid classGuid, string desc, IntPtr hwnd, int flags, ref SP_DEVINFO_DATA data);
    [DllImport("setupapi.dll", SetLastError = true)]
    static extern bool SetupDiSetDeviceRegistryPropertyW(IntPtr set, ref SP_DEVINFO_DATA data, int property, byte[] buffer, int size);
    [DllImport("setupapi.dll", SetLastError = true)]
    static extern bool SetupDiCallClassInstaller(int function, IntPtr set, ref SP_DEVINFO_DATA data);
    [DllImport("setupapi.dll")]
    static extern bool SetupDiDestroyDeviceInfoList(IntPtr set);
    [DllImport("newdev.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool UpdateDriverForPlugAndPlayDevicesW(IntPtr hwnd, string hwid, string inf, int flags, out bool reboot);

    const int DICD_GENERATE_ID = 1, SPDRP_HARDWAREID = 1, DIF_REGISTERDEVICE = 0x19, DIF_REMOVE = 5, INSTALLFLAG_FORCE = 1;

    public static bool CreateAndInstall(string hwid, string inf) {
        Guid display = new Guid("4D36E968-E325-11CE-BFC1-08002BE10318");
        IntPtr set = SetupDiCreateDeviceInfoList(ref display, IntPtr.Zero);
        if (set == new IntPtr(-1)) throw new Win32Exception();
        var data = new SP_DEVINFO_DATA(); data.cbSize = Marshal.SizeOf(data);
        bool registered = false;
        try {
            if (!SetupDiCreateDeviceInfoW(set, "Display", ref display, null, IntPtr.Zero, DICD_GENERATE_ID, ref data)) throw new Win32Exception();
            byte[] ids = System.Text.Encoding.Unicode.GetBytes(hwid + "\0\0");
            if (!SetupDiSetDeviceRegistryPropertyW(set, ref data, SPDRP_HARDWAREID, ids, ids.Length)) throw new Win32Exception();
            if (!SetupDiCallClassInstaller(DIF_REGISTERDEVICE, set, ref data)) throw new Win32Exception();
            registered = true;
            bool reboot;
            if (!UpdateDriverForPlugAndPlayDevicesW(IntPtr.Zero, hwid, inf, INSTALLFLAG_FORCE, out reboot)) throw new Win32Exception();
            return reboot;
        } catch {
            if (registered) SetupDiCallClassInstaller(DIF_REMOVE, set, ref data);  // no half-installed node left behind
            throw;
        } finally {
            SetupDiDestroyDeviceInfoList(set);
        }
    }
}
'@

$existing = Get-PnpDevice -ErrorAction SilentlyContinue | Where-Object { $_.HardwareID -contains $hwid }
if ($existing) {
    Write-Host "Virtual display device already exists ($($existing.InstanceId)); updating its driver only."
    pnputil /add-driver $inf /install | Out-Host
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 259) { throw "pnputil failed with $LASTEXITCODE" }  # 259 = already current
    # The driver reads vdd_settings.xml only at start, so restart it to pick up new modes.
    foreach ($d in @($existing)) {
        Enable-PnpDevice -InstanceId $d.InstanceId -Confirm:$false  # the host may have left it switched off
        pnputil /restart-device $d.InstanceId | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "restarting $($d.InstanceId) failed with $LASTEXITCODE" }
    }
    Write-Host 'Device restarted with the new settings.'
} else {
    $reboot = [VddSetup]::CreateAndInstall($hwid, $inf)
    Write-Host 'Virtual display device created and driver installed.'
    if ($reboot) { Write-Host 'Windows asks for a restart to finish.' }
}

$devices = @(Get-PnpDevice | Where-Object { $_.HardwareID -contains $hwid })
$devices | Format-Table Status, FriendlyName, InstanceId -AutoSize | Out-Host

# 3) Two tasks the (non-elevated) host can trigger to switch the virtual monitor fully on/off,
#    so it disappears from Display settings while the device is unplugged. Each runs one fixed
#    command on this one device; nothing else gains admin rights.
if ($devices.Count -eq 1) {
    $inst = $devices[0].InstanceId
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Highest  # S4U: no console flash
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 1) -MultipleInstances Queue
    # Enable-PnpDevice, not pnputil /enable-device: after a reboot the disabled device is
    # "Disconnected" and pnputil fails with 1167.
    $on = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
        -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -Command `"Enable-PnpDevice -InstanceId '$inst' -Confirm:`$false`""
    $off = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\pnputil.exe" -Argument "/disable-device `"$inst`""
    foreach ($t in @(@('XDisplayFastHost-VddOn', $on), @('XDisplayFastHost-VddOff', $off))) {
        $action = $t[1]
        Register-ScheduledTask -TaskName $t[0] -Action $action -Principal $principal -Settings $settings -Force | Out-Null
        Write-Host "Task $($t[0]) registered for $user."
    }
} else {
    Write-Warning "Expected one virtual display device, found $($devices.Count); on/off tasks not registered."
}
Write-Host 'Done. A new monitor should appear in Settings > System > Display (set it to 2208 x 1244, "Extend").'
