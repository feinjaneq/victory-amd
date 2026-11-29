# One timed run of the balcony route on feinjaneq/victory-amd (kept outside the repo).
#   run-bench.ps1 -Label base -Run 1 [-Seconds 240] [-Set 'K=V;K=V'] [-Shots] [-Play @('-SeriesX')]
# Runs the repo's own _gl79\scripts\play-rx6600.ps1 (its default play settings) with -SeriesS forced,
# no FidelityFX folder (no upscaler, no frame generation), -Build diag (scripted keys need diagnostics),
# -Stats (the 1-s stats line). The save SARC0015 is restored from victory-data\bm-v1-save first.
# Per-frame present times come from the debug event `victory_gpu::frame present`.
param(
    [string]$Label = 'run', [int]$Run = 1, [int]$Seconds = 240,
    [string]$Set = '', [switch]$Shots, [string]$ShotFrames = '1500,2500,3000,4000',
    [string[]]$Play = @('-SeriesS')
)
$repo = 'D:\My Project\victory-amd\_gl79'
$out = 'D:\My Project\victory-amd-bench\runs'
New-Item -ItemType Directory -Force $out | Out-Null
$name = "$Label-$Run"
$log = Join-Path $out "$name.log"
Remove-Item "$log", "$log.out", (Join-Path $out "$name.start") -ErrorAction SilentlyContinue
$data = 'D:\My Project\victory-data'
$saves = Join-Path $data 'amd-data\7952987A\saves'
if (Test-Path $saves) { Remove-Item -Recurse -Force $saves }
New-Item -ItemType Directory -Force (Split-Path $saves) | Out-Null
Copy-Item -Recurse (Join-Path $data 'bm-v1-save\saves') $saves

foreach ($e in @(Get-ChildItem Env:VICTORY_*)) { Remove-Item "Env:$($e.Name)" }
$env:VICTORY_GAME_DIR = 'D:\My Project\School ADVANCED test on claude'
$env:VICTORY_CACHE_DIR = Join-Path $data 'amd-cache'
$env:VICTORY_DATA_DIR = Join-Path $data 'amd-data'
$env:NO_COLOR = '1'
$sets = @('VICTORY_KEYS=20:Enter,26:Enter', 'VICTORY_LOG=info,victory_gpu::frame=debug')
if ($Set) { $sets += $Set }
$args2 = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$repo\scripts\play-rx6600.ps1`"",
    '-Exe', '"D:\My Project\School ADVANCED test on claude\game_scarlett_master.exe"', '-Build', 'diag', '-Stats') + $Play
if ($Shots) {
    $shotDir = Join-Path $out "$name-shots"
    $args2 += @('-ShotFolder', "`"$shotDir`"", '-ShotFrames', $ShotFrames)
}
$args2 += @('-Set', "`"$($sets -join ';')`"")
$start = (Get-Date).ToUniversalTime()
$p = Start-Process -FilePath 'powershell' -ArgumentList $args2 -WorkingDirectory $repo -PassThru -WindowStyle Normal `
    -RedirectStandardError $log -RedirectStandardOutput "$log.out"
$start.ToString('o') | Set-Content (Join-Path $out "$name.start")
# The victory.exe this run's PowerShell started (its child), and only that one.
$v = $null
for ($i = 0; $i -lt 30 -and -not $v; $i++) {
    Start-Sleep -Seconds 1
    $v = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id) AND Name='victory.exe'" | Select-Object -First 1
}
$vid = if ($v) { $v.ProcessId } else { 0 }
$deadline = $start.AddSeconds($Seconds)
while ((Get-Date).ToUniversalTime() -lt $deadline -and -not $p.HasExited) { Start-Sleep -Seconds 2 }
$early = $p.HasExited
if ($vid) { Stop-Process -Id $vid -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
"$name early_exit=$early ps=$($p.Id) victory=$vid"
