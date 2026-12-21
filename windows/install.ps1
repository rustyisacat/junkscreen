# JunkScreen for Windows: run once. Installs Python, ffmpeg and a virtual display driver.
# Undo with uninstall.ps1.
#Requires -Version 5.1
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators')) {
    Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -NoExit -File `"$PSCommandPath`""
    return
}
function Step($text) { Write-Host "== $text" -ForegroundColor Cyan }
function Install-App($id) {
    winget install -e --id $id --source winget --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Null
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) { throw "winget could not install $id ($LASTEXITCODE)" }
}

Step 'Python and ffmpeg'
$python = "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
if (-not (Test-Path $python)) { Install-App Python.Python.3.13 }
if (-not (Test-Path "$env:LOCALAPPDATA\Microsoft\WinGet\Links\ffmpeg.exe") -and -not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Install-App Gyan.FFmpeg }
& $python -m pip install --quiet --disable-pip-version-check zeroconf cryptography
if ($LASTEXITCODE -ne 0) { throw 'pip could not install zeroconf and cryptography' }

Step 'Virtual display driver'
function Display { Get-PnpDevice -Class Display -ErrorAction SilentlyContinue | Where-Object FriendlyName -eq 'Virtual Display Driver' | Select-Object -First 1 }
if (-not (Display)) {
    Install-App Nefarius.nefcon
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'ARM64' } else { 'x64' }
    $nefcon = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter nefconc.exe |
        Where-Object { $_.Directory.Name -eq $arch } | Select-Object -First 1).FullName
    $work = Join-Path $env:TEMP 'junkscreen-driver'
    New-Item -ItemType Directory -Force $work | Out-Null
    Invoke-WebRequest "https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/download/26.12.3/VirtualDisplayDriver-$arch.Driver.Only.zip" -OutFile "$work\vdd.zip"
    if ($arch -eq 'x64' -and (Get-FileHash "$work\vdd.zip").Hash -ne '9238068C6288E05445381E7BFB111D71E1A554D44F5F9293D5156D181C83C066') {
        throw 'the driver download does not match the version this script was tested with'
    }
    Expand-Archive "$work\vdd.zip" $work -Force
    $signature = Get-AuthenticodeSignature "$work\MttVDD.cat"
    if ($signature.Status -ne 'Valid') { throw "the driver's signature is not valid" }
    New-Item -ItemType Directory -Force C:\VirtualDisplayDriver | Out-Null
    Copy-Item "$work\vdd_settings.xml" C:\VirtualDisplayDriver\
    # so Windows does not stop to ask about the driver's publisher
    $store = Get-Item Cert:\LocalMachine\TrustedPublisher; $store.Open('ReadWrite'); $store.Add($signature.SignerCertificate); $store.Close()
    & $nefcon --create-device-node --hardware-id Root\MttVDD --class-name Display --class-guid '4d36e968-e325-11ce-bfc1-08002be10318' | Out-Null
    & $nefcon --install-driver --inf-path "$work\MttVDD.inf" | Out-Null
    Start-Sleep 5
}
$device = Display
if (-not $device) { throw 'the virtual display did not install' }

Step 'On and off switches'
foreach ($task in @{ MonitorOn = '/enable-device'; MonitorOff = '/disable-device' }.GetEnumerator()) {
    $action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\pnputil.exe" -Argument "$($task.Value) `"$($device.InstanceId)`""
    $who = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Highest
    Register-ScheduledTask -TaskPath '\JunkScreen\' -TaskName $task.Key -Action $action -Principal $who -Force | Out-Null
}
pnputil /disable-device "$($device.InstanceId)" | Out-Null

Step 'Firewall: let devices on your own network connect'
# Windows otherwise asks with a popup, and dismissing it leaves a rule that blocks JunkScreen
Get-NetFirewallApplicationFilter -Program $python -ErrorAction SilentlyContinue | Get-NetFirewallRule |
    Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Block' } | Remove-NetFirewallRule
Remove-NetFirewallRule -DisplayName 'JunkScreen' -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName 'JunkScreen' -Direction Inbound -Protocol TCP -LocalPort 8730,8731 -RemoteAddress LocalSubnet -Program $python -Action Allow -Profile Any | Out-Null

Step 'Done'
Write-Host "Start JunkScreen with windows\junkscreen.bat" -ForegroundColor Green
