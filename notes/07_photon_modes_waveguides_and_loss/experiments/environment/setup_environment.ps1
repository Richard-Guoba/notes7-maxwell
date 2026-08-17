param(
    [switch]$RefreshLock
)

$ErrorActionPreference = 'Stop'

function Assert-NotReparsePoint {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path,
        [Parameter(Mandatory = $true)]
        [string]$TargetName
    )

    if (Test-Path -LiteralPath $Path) {
        $Item = Get-Item -LiteralPath $Path -Force
        if (($Item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "$TargetName must not be a reparse point: $Path"
        }
    }
}

function Select-RequirementsFile {
    param(
        [Parameter(Mandatory = $true)]
        [string]$LockPath,
        [Parameter(Mandatory = $true)]
        [string]$RequirementsPath,
        [switch]$RefreshLock
    )

    Assert-NotReparsePoint -Path $LockPath -TargetName 'Requirements lock file'
    if (-not $RefreshLock -and (Test-Path -LiteralPath $LockPath -PathType Leaf)) {
        if ((Get-Item -LiteralPath $LockPath -Force).Length -gt 0) {
            return $LockPath
        }
    }
    return $RequirementsPath
}

function Write-SetupOutputLabel {
    param(
        [Parameter(Mandatory = $true)]
        [string]$OutputPath,
        [Parameter(Mandatory = $true)]
        [string]$Label
    )

    $line = "[$Label]"
    Write-Host $line
    Add-Content -LiteralPath $OutputPath -Value $line -Encoding utf8
}

function Invoke-NativeSetupStep {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Label,
        [Parameter(Mandatory = $true)]
        [scriptblock]$Command,
        [Parameter(Mandatory = $true)]
        [string]$OutputPath
    )

    Write-SetupOutputLabel -OutputPath $OutputPath -Label $Label
    $output = @(& $Command 2>&1 | Tee-Object -FilePath $OutputPath -Append)
    $exitCode = $LASTEXITCODE
    Write-SetupOutputLabel -OutputPath $OutputPath -Label "$Label exit code: $exitCode"
    if ($exitCode -ne 0) {
        throw "$Label failed with exit code $exitCode"
    }
    return $output
}

$BootstrapPython = 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
Assert-NotReparsePoint -Path $PSScriptRoot -TargetName 'Environment root'
$EnvironmentRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$NotesRoot = (Resolve-Path -LiteralPath (Join-Path $EnvironmentRoot '..\..')).Path
$VenvPath = [System.IO.Path]::GetFullPath((Join-Path $EnvironmentRoot '.venv'))
$NotesPrefix = $NotesRoot.TrimEnd('\', '/') + [System.IO.Path]::DirectorySeparatorChar

if (-not $VenvPath.StartsWith(
    $NotesPrefix,
    [System.StringComparison]::OrdinalIgnoreCase
)) {
    throw "Virtual environment target escapes Notes 7: $VenvPath"
}

$VenvPython = Join-Path $VenvPath 'Scripts\python.exe'
$RequirementsPath = Join-Path $EnvironmentRoot 'requirements-win.txt'
$LockPath = Join-Path $EnvironmentRoot 'requirements-win.lock'
$VerifierPath = Join-Path $EnvironmentRoot 'verify_environment.py'
$LogsPath = Join-Path $EnvironmentRoot 'logs'

Assert-NotReparsePoint -Path $VenvPath -TargetName 'Virtual environment'
Assert-NotReparsePoint -Path $VenvPython -TargetName 'Virtual environment Python'
Assert-NotReparsePoint -Path $RequirementsPath -TargetName 'Requirements file'
Assert-NotReparsePoint -Path $VerifierPath -TargetName 'Environment verifier'
Assert-NotReparsePoint -Path $LockPath -TargetName 'Requirements lock file'
Assert-NotReparsePoint -Path $LogsPath -TargetName 'Logs directory'
if (-not (Test-Path -LiteralPath $LogsPath -PathType Container)) {
    New-Item -ItemType Directory -LiteralPath $LogsPath | Out-Null
}
Assert-NotReparsePoint -Path $LogsPath -TargetName 'Logs directory'

$Timestamp = Get-Date -Format 'yyyyMMddTHHmmssfff'
$TranscriptId = [guid]::NewGuid().ToString('N')
$TranscriptPath = Join-Path $LogsPath "setup-$Timestamp-$TranscriptId.txt"
$OutputId = [guid]::NewGuid().ToString('N')
$SetupOutputPath = Join-Path $LogsPath "setup-output-$Timestamp-$OutputId.txt"
Assert-NotReparsePoint -Path $TranscriptPath -TargetName 'Setup transcript'
Assert-NotReparsePoint -Path $SetupOutputPath -TargetName 'Setup output log'
$TranscriptStarted = $false
Start-Transcript -LiteralPath $TranscriptPath | Out-Null
$TranscriptStarted = $true

try {
    if (-not (Test-Path -LiteralPath $BootstrapPython -PathType Leaf)) {
        throw "Bootstrap interpreter was not found: $BootstrapPython"
    }
    if (-not (Test-Path -LiteralPath $RequirementsPath -PathType Leaf)) {
        throw "Requirements file was not found: $RequirementsPath"
    }
    if (-not (Test-Path -LiteralPath $VerifierPath -PathType Leaf)) {
        throw "Environment verifier was not found: $VerifierPath"
    }

    Assert-NotReparsePoint -Path $VenvPath -TargetName 'Virtual environment'
    Assert-NotReparsePoint -Path $VenvPython -TargetName 'Virtual environment Python'
    if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
        if (Test-Path -LiteralPath $VenvPath) {
            throw "Existing virtual environment is incomplete and will not be recreated: $VenvPath"
        }
        Invoke-NativeSetupStep -Label 'Virtual environment creation' -OutputPath $SetupOutputPath -Command {
            & $BootstrapPython -m venv $VenvPath
        }
    }

    Assert-NotReparsePoint -Path $VenvPath -TargetName 'Virtual environment'
    Assert-NotReparsePoint -Path $VenvPython -TargetName 'Virtual environment Python'
    Invoke-NativeSetupStep -Label 'pip upgrade' -OutputPath $SetupOutputPath -Command {
        & $VenvPython -m pip install --upgrade pip
    }

    $InstallRequirementsPath = Select-RequirementsFile -LockPath $LockPath -RequirementsPath $RequirementsPath -RefreshLock:$RefreshLock
    Invoke-NativeSetupStep -Label "Dependency installation from $(Split-Path -Leaf $InstallRequirementsPath)" -OutputPath $SetupOutputPath -Command {
        & $VenvPython -m pip install -r $InstallRequirementsPath
    }

    $FreezeOutput = Invoke-NativeSetupStep -Label 'Dependency lock generation' -OutputPath $SetupOutputPath -Command {
        & $VenvPython -m pip freeze
    }
    $FreezeOutput | ForEach-Object { Write-Host $_ }
    Assert-NotReparsePoint -Path $LockPath -TargetName 'Requirements lock file'
    $FreezeOutput | Set-Content -LiteralPath $LockPath -Encoding utf8

    Assert-NotReparsePoint -Path $VerifierPath -TargetName 'Environment verifier'
    Invoke-NativeSetupStep -Label 'Smoke verifier' -OutputPath $SetupOutputPath -Command {
        & $VenvPython $VerifierPath
    }
}
finally {
    if ($TranscriptStarted) {
        Stop-Transcript | Out-Null
    }
}
