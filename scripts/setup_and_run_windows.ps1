$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
New-Item -ItemType Directory -Force -Path "logs" | Out-Null

Write-Host "Local PO Invoice Checker is starting..."
Write-Host "This app runs locally only."
Write-Host "Do not close this window while using the app."

function Test-PythonCommand {
    param([string[]]$CommandParts)
    try {
        $code = "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
        $pyArgs = @()
        if ($CommandParts.Count -gt 1) {
            $pyArgs = $CommandParts[1..($CommandParts.Count - 1)]
        }
        & $CommandParts[0] @pyArgs -c $code | Out-Null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

$PythonCommand = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    if (Test-PythonCommand @("py", "-3")) {
        $PythonCommand = @("py", "-3")
    }
}
if ($null -eq $PythonCommand -and (Get-Command python -ErrorAction SilentlyContinue)) {
    if (Test-PythonCommand @("python")) {
        $PythonCommand = @("python")
    }
}

if ($null -eq $PythonCommand) {
    Write-Host "Python 3.10+ is required. Install it from https://www.python.org/downloads/ then run this again."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $answer = Read-Host "winget was found. Install Python 3.12 now with winget? [y/N]"
        if ($answer -match "^(y|yes)$") {
            winget install --id Python.Python.3.12 -e
            if (Test-PythonCommand @("py", "-3")) {
                $PythonCommand = @("py", "-3")
            }
        }
    }
}

if ($null -eq $PythonCommand) {
    exit 1
}

$pythonArgs = @()
if ($PythonCommand.Count -gt 1) {
    $pythonArgs = $PythonCommand[1..($PythonCommand.Count - 1)]
}
& $PythonCommand[0] @pythonArgs "scripts/check_prereqs.py" "--platform" "windows" "--run"
exit $LASTEXITCODE
