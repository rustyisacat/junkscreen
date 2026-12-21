# Removes the virtual display driver and switches that install.ps1 added. Python and ffmpeg stay.
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators')) {
    Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -NoExit -File `"$PSCommandPath`""
    return
}
Get-ScheduledTask -TaskPath '\JunkScreen\' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false
Get-PnpDevice -Class Display -ErrorAction SilentlyContinue | Where-Object FriendlyName -eq 'Virtual Display Driver' |
    ForEach-Object { pnputil /remove-device "$($_.InstanceId)" }
Get-WindowsDriver -Online | Where-Object OriginalFileName -like '*mttvdd.inf' |
    ForEach-Object { pnputil /delete-driver $_.Driver /uninstall /force }
Get-ChildItem Cert:\LocalMachine\TrustedPublisher | Where-Object Subject -like 'CN=SignPath Foundation*' | Remove-Item
Remove-Item -Recurse -Force C:\VirtualDisplayDriver -ErrorAction SilentlyContinue
netsh advfirewall firewall delete rule name=JunkScreen | Out-Null
Write-Host 'JunkScreen parts removed.' -ForegroundColor Green
