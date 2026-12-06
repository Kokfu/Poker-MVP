param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[a-f0-9]{40}$')]
    [string]$PlanCommit,
    [switch]$Resume
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = (Resolve-Path (Join-Path $repo 'backend/.venv/Scripts/python.exe')).Path
$userTemp = [Environment]::GetEnvironmentVariable('TEMP', 'User')
if (!$userTemp) { $userTemp = $env:TEMP }
$studyRoot = Join-Path $userTemp 'poker-study-1206'
$worktree = Join-Path $studyRoot 'worktree'
$pidPath = Join-Path $studyRoot 'pid.json'
$statusPath = Join-Path $studyRoot 'status.json'

if (Test-Path -LiteralPath $pidPath) {
    $studyPid = Get-Content -LiteralPath $pidPath -Raw | ConvertFrom-Json
    if (Get-Process -Id $studyPid -ErrorAction SilentlyContinue) {
        throw "PID $studyPid is still present. Inspect the study log before resuming."
    }
}
if (Test-Path -LiteralPath $statusPath) {
    $status = Get-Content -LiteralPath $statusPath -Raw | ConvertFrom-Json
    if ($status.finished) { throw 'This development study has already finished.' }
}
if (!$Resume -and (Test-Path -LiteralPath (Join-Path $studyRoot 'plan.json'))) {
    throw 'Existing checkpoints require -Resume.'
}

New-Item -ItemType Directory -Force -Path $studyRoot | Out-Null
if (!(Test-Path -LiteralPath $worktree)) {
    git -C $repo worktree add --detach $worktree $PlanCommit
    if ($LASTEXITCODE -ne 0) { throw 'Creating the frozen worktree failed.' }
}
$head = git -C $worktree rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $head -ne $PlanCommit) { throw 'The worktree is at the wrong revision.' }
$dirty = git -C $worktree status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $dirty) { throw 'The worktree must be clean.' }

$env:COACH_DB_PATH = Join-Path $studyRoot 'coach.sqlite'
if (!(Test-Path -LiteralPath $env:COACH_DB_PATH)) {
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
    try {
        $freeBytes = [uint64](Get-Counter '\Memory\Available Bytes').CounterSamples[0].CookedValue
    } catch {
        Write-Warning 'Available physical memory could not be measured. Starting one worker.'
    }
}
$workers = 1
if ($freeBytes -ge 4GB) { $workers = 2 }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$arguments = @('-u', '-m', 'simulation.memory_followup', '--scratch', ('"' + $studyRoot + '"'), '--workers', "$workers")
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory (Join-Path $worktree 'backend') `
    -WindowStyle Hidden -RedirectStandardOutput (Join-Path $studyRoot "workers-$stamp.log") `
    -RedirectStandardError (Join-Path $studyRoot "checkpoints-$stamp.log") -PassThru
[pscustomobject]@{
    LauncherPid = $process.Id
    StudyPidFile = $pidPath
    Workers = $workers
    FreePhysicalBytes = $freeBytes
    Log = Join-Path $studyRoot 'study.log'
}
