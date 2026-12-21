# Removes the virtual display driver and switches that install.ps1 added. Python and ffmpeg stay.
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators')) {
    Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -NoExit -File `"$PSCommandPath`""
    return
}
Get-ScheduledTask -TaskPath '\JunkScreen\' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false
# only what install.ps1 recorded as added by it; a driver you installed yourself stays
$record = 'HKLM:\SOFTWARE\JunkScreen'
$added = Get-ItemProperty $record -ErrorAction SilentlyContinue
if ($added.Driver -eq 1) {
    Get-PnpDevice -Class Display -ErrorAction SilentlyContinue | Where-Object { $_.HardwareID -contains 'Root\MttVDD' } |
        ForEach-Object { pnputil /remove-device "$($_.InstanceId)" }
    Get-WindowsDriver -Online | Where-Object OriginalFileName -like '*mttvdd.inf' |
        ForEach-Object { pnputil /delete-driver $_.Driver /uninstall /force }
}
if ($added.Certificate) { Remove-Item "Cert:\LocalMachine\TrustedPublisher\$($added.Certificate)" -ErrorAction SilentlyContinue }
if ($added.Folder -eq 1) { Remove-Item -Recurse -Force C:\VirtualDisplayDriver -ErrorAction SilentlyContinue }
Remove-Item $record -ErrorAction SilentlyContinue
Remove-Item "$PSScriptRoot\python.txt" -ErrorAction SilentlyContinue
netsh advfirewall firewall delete rule name=JunkScreen | Out-Null
Write-Host 'JunkScreen parts removed.' -ForegroundColor Green
