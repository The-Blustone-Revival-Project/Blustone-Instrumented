param([switch]$Install, [switch]$Launch, [switch]$PreseedResources, [ValidateSet('fast','strict')][string]$GraphicsMode='fast')
$ErrorActionPreference = 'Stop'
$labRoot = $PSScriptRoot
$instrumentedRoot = Split-Path $labRoot
$serverRoot = Join-Path (Split-Path $instrumentedRoot) 'Blustone-Server'
function Run-Docker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker failed: $($args -join ' ')" }
}
$apkPath = Join-Path $instrumentedRoot 'local/legacy-analysis/instrumented-apk/BLUSTONE-Instrumented.apk'
$expectedApk = '5d0d409ab148a2a74c6e075a28751895071ee671d4c97efbd1049c3221a3dd03'
if ((Get-FileHash -LiteralPath $apkPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedApk) {
    throw 'APK differs from the existing +15 release; no install attempted.'
}
Run-Docker build -t blustone-server:android-lab-20261027 $serverRoot
Run-Docker build -t blustone-android:stream-candidate $labRoot
Run-Docker build -f (Join-Path $labRoot 'Dockerfile.nvenc') -t blustone-android:nvenc-candidate $labRoot
# Builds have now woken the actual backend. Load KVM into this VM immediately
# before attaching its device; an earlier backend instance may have gone away.
& wsl -d docker-desktop -u root -- sh -c 'test -c /dev/kvm || modprobe kvm_intel; test -c /dev/kvm && chmod 660 /dev/kvm'
if ($LASTEXITCODE -ne 0) { throw 'KVM initialization failed; no WSL restart was attempted.' }
Run-Docker compose -f (Join-Path $labRoot 'compose.yaml') up -d
if ($Install -or $Launch) {
    $ready = $false
    for ($attempt=0; $attempt -lt 120; $attempt++) {
        $boot = & docker compose -f (Join-Path $labRoot 'compose.yaml') exec -T android adb -s emulator-5554 shell getprop sys.boot_completed 2>$null
        if ($LASTEXITCODE -eq 0 -and "$boot".Trim() -eq '1') { $ready = $true; break }
        Start-Sleep -Seconds 3
    }
    if (-not $ready) { throw 'Android did not finish booting. Persistent lab volumes were preserved.' }
}
if ($Install -or $Launch -or $PreseedResources) {
    $labReady = $false
    for ($attempt=0; $attempt -lt 60; $attempt++) {
        try {
            $labStatus = Invoke-RestMethod http://127.0.0.1:18081/api/status -TimeoutSec 3
            if ($labStatus.ready) { $labReady=$true; break }
        } catch { }
        Start-Sleep -Seconds 2
    }
    if (-not $labReady) { throw 'Android display or replica resource snapshot is not ready; app was not launched.' }
}
if ($Install) {
    $existing = & docker compose -f (Join-Path $labRoot 'compose.yaml') exec -T android adb -s emulator-5554 shell pm path com.vshower.prd_sr.instrumented
    if ("$existing" -match 'package:') { Write-Host 'Existing lab installation preserved.' }
    else {
        Run-Docker compose -f (Join-Path $labRoot 'compose.yaml') exec -T android adb -s emulator-5554 install /lab/Blustone.apk
        $PreseedResources = $true
    }
}
if ($PreseedResources) {
    & python (Join-Path $labRoot 'seed_resources.py')
    if ($LASTEXITCODE -ne 0) { throw 'Resource bootstrap refused; existing lab files preserved.' }
}
if ($Install -or $Launch) {
    $graphicsArguments = @((Join-Path $labRoot 'graphics_mode.py'), $GraphicsMode)
    if ($Launch) { $graphicsArguments += '--launch' }
    & python @graphicsArguments
    if ($LASTEXITCODE -ne 0) { throw 'Lab graphics preset failed; existing saves and backups preserved.' }
}
Write-Host 'Viewer: http://127.0.0.1:18081/ — all lab state is isolated from BlueStacks.'
