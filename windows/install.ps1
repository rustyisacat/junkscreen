# JunkScreen for Windows: run once. Installs Python, ffmpeg and a virtual display driver.
# Undo with uninstall.ps1.
#Requires -Version 5.1
param([switch]$UseExistingDriver)  # share a Virtual Display Driver you installed yourself
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators')) {
    Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -NoExit -File `"$PSCommandPath`" $(if ($UseExistingDriver) { '-UseExistingDriver' })"
    return
}
# A different administrator's password would install everything into that account instead of yours
$console = (Get-CimInstance Win32_ComputerSystem).UserName
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
if ($console -and $console -ne $me) { throw "you are signed in as $console but this runs as $me. Your own account needs to be an administrator." }
function Step($text) { Write-Host "== $text" -ForegroundColor Cyan }
function Install-App($id) {
    winget install -e --id $id --source winget --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Null
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) { throw "winget could not install $id ($LASTEXITCODE)" }
}

# What this installer added, so uninstall.ps1 removes that and nothing of yours
$record = 'HKLM:\SOFTWARE\JunkScreen'
if (-not (Test-Path $record)) { New-Item $record | Out-Null }
function Remember($name, $value) { Set-ItemProperty $record -Name $name -Value $value }
$ours = (Get-ItemProperty $record).Driver -eq 1

function Devices { @(Get-PnpDevice -Class Display -ErrorAction SilentlyContinue | Where-Object { $_.HardwareID -contains 'Root\MttVDD' }) }
function Display { Devices | Where-Object FriendlyName -eq 'Virtual Display Driver' | Select-Object -First 1 }
if (@(Devices).Count -and -not $ours -and -not $UseExistingDriver) {
    throw 'You already have Virtual Display Driver. JunkScreen would switch that screen off when it is not running. To allow that, run: install.ps1 -UseExistingDriver'
}

Step 'Python and ffmpeg'
function Find-Python {
    foreach ($hive in 'HKCU:', 'HKLM:') {
        foreach ($key in Get-ChildItem "$hive\SOFTWARE\Python\PythonCore" -ErrorAction SilentlyContinue | Where-Object PSChildName -match '^3\.(1[1-9])(-arm64)?$' | Sort-Object PSChildName -Descending) {
            $found = (Get-ItemProperty "$($key.PSPath)\InstallPath" -ErrorAction SilentlyContinue).ExecutablePath
            if ($found -and (Test-Path $found)) { return $found }
        }
    }
}
$python = Find-Python
if (-not $python) { Install-App Python.Python.3.13; $python = Find-Python }
if (-not $python) { throw 'Python was installed but cannot be found' }
Set-Content "$PSScriptRoot\python.txt" $python -Encoding OEM  # for junkscreen.bat
if (-not (Test-Path "$env:LOCALAPPDATA\Microsoft\WinGet\Links\ffmpeg.exe") -and -not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Install-App Gyan.FFmpeg }
& $python -m pip install --quiet --disable-pip-version-check zeroconf cryptography
if ($LASTEXITCODE -ne 0) { throw 'pip could not install zeroconf and cryptography' }

Step 'Virtual display driver'
if (-not (Display)) {
    Install-App Nefarius.nefcon
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'ARM64' } else { 'x64' }
    $nefcon = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Nefarius.nefcon*" -Recurse -Filter nefconc.exe |
        Where-Object { $_.Directory.Name -eq $arch } | Select-Object -First 1).FullName
    if (-not $nefcon) { throw 'nefcon was installed but cannot be found' }
    $work = Join-Path $env:TEMP 'junkscreen-driver'
    New-Item -ItemType Directory -Force $work | Out-Null
    Invoke-WebRequest "https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/download/26.12.3/VirtualDisplayDriver-$arch.Driver.Only.zip" -OutFile "$work\vdd.zip" -UseBasicParsing
    $expected = @{ x64 = '9238068C6288E05445381E7BFB111D71E1A554D44F5F9293D5156D181C83C066'
                   ARM64 = '7CAB01391C58219FD37D04D01114A1F9B55241C321B3B0B074FFBAA3868C2274' }
    if ((Get-FileHash "$work\vdd.zip").Hash -ne $expected[$arch]) { throw 'the driver download does not match the version this script was written for' }
    Expand-Archive "$work\vdd.zip" $work -Force
    $signature = Get-AuthenticodeSignature "$work\MttVDD.cat"
    if ($signature.Status -ne 'Valid') { throw "the driver's signature is not valid" }
    Remember Driver 1  # before changing anything, so a half-finished install is still ours to finish or remove
    if (-not (Test-Path C:\VirtualDisplayDriver)) { New-Item -ItemType Directory C:\VirtualDisplayDriver | Out-Null; Remember Folder 1 }
    if (-not (Test-Path C:\VirtualDisplayDriver\vdd_settings.xml)) { Copy-Item "$work\vdd_settings.xml" C:\VirtualDisplayDriver\ }
    # so Windows does not stop to ask about the driver's publisher
    $signer = $signature.SignerCertificate
    if (-not (Test-Path "Cert:\LocalMachine\TrustedPublisher\$($signer.Thumbprint)")) {
        $store = Get-Item Cert:\LocalMachine\TrustedPublisher; $store.Open('ReadWrite'); $store.Add($signer); $store.Close()
        Remember Certificate $signer.Thumbprint
    }
    if (-not @(Devices).Count) {
        & $nefcon --create-device-node --hardware-id Root\MttVDD --class-name Display --class-guid '4d36e968-e325-11ce-bfc1-08002be10318' | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "could not create the display device ($LASTEXITCODE)" }
    }
    & $nefcon --install-driver --inf-path "$work\MttVDD.inf" | Out-Null
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 3010) { throw "could not install the display driver ($LASTEXITCODE)" }
    for ($i = 0; $i -lt 60 -and -not (Display); $i++) { Start-Sleep 1 }
}
$device = Display
if (-not $device) { throw 'the virtual display did not start; restart Windows and run this again' }

Step 'On and off switches'
foreach ($task in @{ MonitorOn = '/enable-device'; MonitorOff = '/disable-device' }.GetEnumerator()) {
    $action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\pnputil.exe" -Argument "$($task.Value) `"$($device.InstanceId)`""
    $who = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Highest
    $extra = @{}
    # also off at every sign-in: after a shutdown or a crash the extra screen must not stay
    if ($task.Key -eq 'MonitorOff') { $extra.Trigger = New-ScheduledTaskTrigger -AtLogOn -User $me }
    Register-ScheduledTask -TaskPath '\JunkScreen\' -TaskName $task.Key -Action $action -Principal $who -Force @extra | Out-Null
}
pnputil /disable-device "$($device.InstanceId)" | Out-Null

Step 'Firewall: let devices on your own network connect'
# Windows otherwise asks with a popup, and dismissing it leaves a rule that blocks JunkScreen
Get-NetFirewallApplicationFilter -Program $python -ErrorAction SilentlyContinue | Get-NetFirewallRule |
    Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Block' } | Remove-NetFirewallRule
Remove-NetFirewallRule -DisplayName 'JunkScreen' -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName 'JunkScreen' -Direction Inbound -Protocol TCP -LocalPort 8730,8731 -RemoteAddress LocalSubnet -Program $python -Action Allow -Profile Any | Out-Null
# the app finds this computer by asking on UDP 5353
New-NetFirewallRule -DisplayName 'JunkScreen' -Direction Inbound -Protocol UDP -LocalPort 5353 -RemoteAddress LocalSubnet -Program $python -Action Allow -Profile Any | Out-Null

Step 'Done'
Write-Host "Start JunkScreen with windows\junkscreen.bat" -ForegroundColor Green
