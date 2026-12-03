<#
.SYNOPSIS
  Measures the ASOP Overlay's frame-time cost over a running Star Citizen session.

.DESCRIPTION
  Records Star Citizen's per-frame present interval with Intel PresentMon for each
  overlay state below (60 s each by default), plus ASOPOverlay.exe CPU over the same
  window, and writes a summary next to the raw CSVs.

  States (the script pauses before each one so you can set it up in game):
    1 overlay-off         overlay stopped (Stop Overlay on the Overlay tab)
    2 overlay-on-closed   overlay started, drawer closed
    3 tab-events          drawer open on Events
    4 tab-loot            drawer open on Loot
    5 tab-trades          drawer open on Trades
    6 tab-jobs            drawer open on Jobs
    7 overlay-off-again   overlay stopped again (checks the scene did not drift)

  Before you start: sign in to ASOP (Overlay tab, ASOP Terminal) so the tabs
  read and poll as they do for players (a tab polls only while it is open),
  and keep Events, Loot, Trades and Jobs ticked under Drawer. Open a tab with
  its own hotkey (Overlay tabs > Tab hotkeys) or with the drawer hotkey and a
  click. A tab ASOP has switched off is not in the drawer: type s to skip it.

  Stand still in the same spot, same view, for every state (a hangar or a station
  interior works well) so the scene is comparable.

.PARAMETER PresentMon
  Path to PresentMon-<version>-x64.exe (https://github.com/GameTechDev/PresentMon/releases).
  Run this script from an elevated PowerShell, or be in "Performance Log Users".

.PARAMETER Seconds
  Seconds per state (default 60).

.EXAMPLE
  .\measure.ps1 -PresentMon C:\Tools\PresentMon-2.3.1-x64.exe
#>
param(
  [Parameter(Mandatory = $true)][string]$PresentMon,
  [int]$Seconds = 60,
  [string]$OutDir = (Join-Path $PWD ("frametime-" + (Get-Date -Format "yyyyMMdd-HHmm")))
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $PresentMon)) { throw "PresentMon not found at $PresentMon" }
if (-not (Get-Process -Name StarCitizen -ErrorAction SilentlyContinue)) { throw "Start Star Citizen first." }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$states = @(
  @{ key = "overlay-off";       how = "Press Stop Overlay on ASOP Overlay's Overlay tab (the app stays open)." },
  @{ key = "overlay-on-closed"; how = "Press Start Overlay. Keep the drawer closed." },
  @{ key = "tab-events";        how = "Open the drawer on Events." },
  @{ key = "tab-loot";          how = "Open the drawer on Loot." },
  @{ key = "tab-trades";        how = "Open the drawer on Trades." },
  @{ key = "tab-jobs";          how = "Open the drawer on Jobs." },
  @{ key = "overlay-off-again"; how = "Press Stop Overlay again." }
)

function Get-OverlayCpuSeconds {
  $p = Get-Process -Name ASOPOverlay -ErrorAction SilentlyContinue
  if ($p) { return ($p | Measure-Object -Property CPU -Sum).Sum } else { return $null }
}

function Get-Percentile([double[]]$sorted, [double]$q) {
  if ($sorted.Count -eq 0) { return [double]::NaN }
  $i = [math]::Min($sorted.Count - 1, [math]::Max(0, [int][math]::Ceiling($q * $sorted.Count) - 1))
  return $sorted[$i]
}

$rows = @()
foreach ($s in $states) {
  Write-Host ""
  Write-Host ("[{0}] {1}" -f $s.key, $s.how) -ForegroundColor Cyan
  $answer = Read-Host "Go back to the game, set it up, then come back and press Enter (recording starts 10 s later), or type s to skip"
  if ($answer -eq "s") { Write-Host "  skipped"; continue }
  Start-Sleep -Seconds 10
  $csv = Join-Path $OutDir ($s.key + ".csv")
  $cpu0 = Get-OverlayCpuSeconds
  & $PresentMon --process_name StarCitizen.exe --output_file $csv --timed $Seconds --terminate_after_timed --stop_existing_session --v1_metrics | Out-Null
  $cpu1 = Get-OverlayCpuSeconds

  $ft = Import-Csv $csv | Where-Object { $_.MsBetweenPresents -as [double] } | ForEach-Object { [double]$_.MsBetweenPresents }
  $sorted = [double[]]($ft | Sort-Object)
  $mean = if ($sorted.Count) { ($sorted | Measure-Object -Average).Average } else { [double]::NaN }
  $p99 = Get-Percentile $sorted 0.99
  $cpuPct = if ($cpu0 -ne $null -and $cpu1 -ne $null) { [math]::Round(100 * ($cpu1 - $cpu0) / $Seconds / [Environment]::ProcessorCount, 2) } else { "" }
  $rows += [pscustomobject]@{
    state            = $s.key
    frames           = $sorted.Count
    mean_ms          = [math]::Round($mean, 2)
    p50_ms           = [math]::Round((Get-Percentile $sorted 0.50), 2)
    p99_ms           = [math]::Round($p99, 2)
    avg_fps          = if ($mean -gt 0) { [math]::Round(1000 / $mean, 1) } else { "" }
    one_pct_low_fps  = if ($p99 -gt 0) { [math]::Round(1000 / $p99, 1) } else { "" }
    overlay_cpu_pct  = $cpuPct
  }
  Write-Host ("  {0} frames, mean {1:N2} ms, p99 {2:N2} ms" -f $sorted.Count, $mean, $p99)
}

$summary = Join-Path $OutDir "summary.csv"
$rows | Export-Csv -NoTypeInformation -Path $summary
$base = ($rows | Where-Object { $_.state -eq "overlay-off" } | Select-Object -First 1).mean_ms
$md = @("# ASOP Overlay frame-time run", "", "Date: $(Get-Date -Format s)  Seconds per state: $Seconds  CPU: $((Get-CimInstance Win32_Processor | Select-Object -First 1).Name)  GPU: $((Get-CimInstance Win32_VideoController | Select-Object -First 1).Name)", "",
        "| State | Frames | Mean ms | p50 ms | p99 ms | Avg FPS | 1% low FPS | Mean vs off | Overlay CPU % |", "|---|---|---|---|---|---|---|---|---|")
foreach ($r in $rows) {
  $delta = if ($base) { "{0:+0.00;-0.00} ms" -f ($r.mean_ms - $base) } else { "" }
  $md += "| $($r.state) | $($r.frames) | $($r.mean_ms) | $($r.p50_ms) | $($r.p99_ms) | $($r.avg_fps) | $($r.one_pct_low_fps) | $delta | $($r.overlay_cpu_pct) |"
}
$md | Set-Content -Encoding UTF8 (Join-Path $OutDir "summary.md")
Write-Host ""
Write-Host "Done. Send the folder $OutDir (CSV files + summary.md); it holds no personal data." -ForegroundColor Green
