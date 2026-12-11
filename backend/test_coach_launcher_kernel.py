"""Exercise the launcher child-process environment without starting a server."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest


POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")
LAUNCHER = Path(__file__).resolve().parents[1] / "scripts" / "start-coach.ps1"
HARNESS = r"""
param([string]$Launcher, [string]$RequestFast, [string]$HasNumba)
$ErrorActionPreference = 'Stop'
$tokens = $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($Launcher, [ref]$tokens, [ref]$errors)
if ($errors -or 'FastSolver' -notin $ast.ParamBlock.Parameters.Name.VariablePath.UserPath) {
    throw 'Missing FastSolver or invalid PowerShell'
}
$block = $ast.Find({
    param($node)
    $node -is [System.Management.Automation.Language.TryStatementAst] -and
    $node.Body.Extent.Text.Contains('$api = Start-Process -FilePath $CoachPython')
}, $true)
if (-not $block) { throw 'Missing the Coach launch block' }

$FastSolver = $RequestFast -eq 'yes'
$CoachPython = 'Invoke-TestPython'
$CoachBackend = '.'
$coachArguments = @('-m', 'coach.launcher')
$log = @{apiOut = 'backend.log'; apiErr = 'backend-errors.log'}
$env:POKER_COACH_SOLVER_KERNEL = 'inherited'
$script:probes = 0
function Invoke-TestPython {
    if ($args[0] -ne '-c' -or $args[1] -notmatch "find_spec\('numba'\)") { throw 'Unexpected Python command' }
    $script:probes++
    $global:LASTEXITCODE = if ($HasNumba -eq 'yes') { 0 } else { 1 }
}
function Start-Process {
    $script:childKernel = $env:POKER_COACH_SOLVER_KERNEL
    [pscustomobject]@{Id = 42}
}

. ([scriptblock]::Create($block.Extent.Text))
[pscustomobject]@{
    parent = $env:POKER_COACH_SOLVER_KERNEL
    child = $script:childKernel
    probes = $script:probes
    pid = $api.Id
} | ConvertTo-Json -Compress
"""


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell unavailable")
@pytest.mark.parametrize(
    "request_fast, has_numba, child, probes, shows_install",
    [
        ("no", "yes", "inherited", 0, False),
        ("yes", "yes", "numba", 1, False),
        ("yes", "no", "numpy", 1, True),
    ],
)
def test_launcher_fast_solver(tmp_path, request_fast, has_numba, child, probes, shows_install):
    harness = tmp_path / "launch-environment.ps1"
    harness.write_text(HARNESS, encoding="utf-8")
    command = [POWERSHELL, "-NoProfile", "-NonInteractive"]
    if os.name == "nt":
        command.extend(["-ExecutionPolicy", "Bypass"])
    result = subprocess.run(
        [*command, "-File", str(harness), str(LAUNCHER), request_fast, has_numba],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    *messages, state = result.stdout.splitlines()
    assert json.loads(state) == {"parent": "inherited", "child": child, "probes": probes, "pid": 42}
    hint = "backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-kernel.txt"
    assert sum(hint in message for message in messages) == int(shows_install)
