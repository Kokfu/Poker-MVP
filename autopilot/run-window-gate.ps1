param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[a-f0-9]{40}$')]
    [string]$RegistrationCommit,
    [switch]$Resume
)

# Launch or resume the registered December 5 window_120 holdout gate as a detached process.
# The gate runs from a frozen, clean worktree at the registration commit, outside OneDrive.

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = (Resolve-Path (Join-Path $repo 'backend/.venv/Scripts/python.exe')).Path
$userTemp = [Environment]::GetEnvironmentVariable('TEMP', 'User')
if (!$userTemp) { $userTemp = $env:TEMP }
$gateRoot = Join-Path $userTemp 'poker-gate-1205'
$worktree = Join-Path $gateRoot 'worktree'
$run = Join-Path $gateRoot 'holdout'
$registration = Join-Path $worktree 'autopilot/prereg-window-120.md'

$gatePidPath = Join-Path $run 'pid.json'
if (Test-Path -LiteralPath $gatePidPath) {
    $gatePid = Get-Content -LiteralPath $gatePidPath -Raw | ConvertFrom-Json
    if (Get-Process -Id $gatePid -ErrorAction SilentlyContinue) {
        throw "PID $gatePid is still present. Inspect the gate log before resuming."
    }
}
$statusPath = Join-Path $run 'status.json'
if (Test-Path -LiteralPath $statusPath) {
    $status = Get-Content -LiteralPath $statusPath -Raw | ConvertFrom-Json
    if ($status.finished) { throw 'This holdout run has already finished.' }
}
if (!$Resume -and (Test-Path -LiteralPath (Join-Path $run 'plan.json'))) {
    throw 'A prior holdout run exists. Resume explicitly after checking its PID and log.'
}

New-Item -ItemType Directory -Force -Path $gateRoot | Out-Null
if (!(Test-Path -LiteralPath $worktree)) {
    git -C $repo worktree add --detach $worktree $RegistrationCommit
    if ($LASTEXITCODE -ne 0) { throw 'Creating the frozen worktree failed.' }
}
$head = git -C $worktree rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $head -ne $RegistrationCommit) {
    throw 'The holdout worktree is at the wrong revision.'
}
$dirty = git -C $worktree status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $dirty) { throw 'The holdout worktree is not clean.' }
if (!(Test-Path -LiteralPath $registration -PathType Leaf)) { throw 'The registration is missing.' }

$env:COACH_DB_PATH = Join-Path $gateRoot 'coach.sqlite'
if (!(Test-Path -LiteralPath $env:COACH_DB_PATH -PathType Leaf)) {
    Copy-Item -LiteralPath (Join-Path $repo 'backend/data/coach.sqlite') -Destination $env:COACH_DB_PATH
}
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:PYTHONNOUSERSITE = '1'
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue

$freeBytes = $null
try {
    $freeBytes = [uint64](Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory * 1KB
} catch {
    Write-Warning 'Available physical memory could not be measured. Starting one worker.'
}
$workers = 1
if ($freeBytes -ge 4GB) { $workers = 2 }

New-Item -ItemType Directory -Force -Path $run | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$arguments = @('-u', '-m', 'simulation.window_gate',
    '--scratch', ('"' + $run + '"'), '--registration', ('"' + $registration + '"'),
    '--workers', "$workers")
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory (Join-Path $worktree 'backend') `
    -WindowStyle Hidden -RedirectStandardOutput (Join-Path $run "workers-$stamp.log") `
    -RedirectStandardError (Join-Path $run "checkpoints-$stamp.log") -PassThru
[pscustomobject]@{
    LauncherPid = $process.Id
    GatePidFile = $gatePidPath
    Workers = $workers
    FreePhysicalBytes = $freeBytes
    Log = Join-Path $run 'gate.log'
}
