# Task 6 review package

Complete Task 6 source/test files and generated evidence for read-only review.
The workspace has no Git repository.

## `experiments/environment/setup_environment.ps1`

```powershell
$ErrorActionPreference = 'Stop'

$BootstrapPython = 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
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

if (-not (Test-Path -LiteralPath $LogsPath -PathType Container)) {
    New-Item -ItemType Directory -LiteralPath $LogsPath | Out-Null
}

$Timestamp = Get-Date -Format 'yyyyMMddTHHmmssfff'
$TranscriptPath = Join-Path $LogsPath "setup-$Timestamp.txt"
$TranscriptStarted = $false
Start-Transcript -LiteralPath $TranscriptPath -Force | Out-Null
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

    if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
        if (Test-Path -LiteralPath $VenvPath) {
            throw "Existing virtual environment is incomplete and will not be recreated: $VenvPath"
        }
        & $BootstrapPython -m venv $VenvPath
        if ($LASTEXITCODE -ne 0) {
            throw "Virtual environment creation failed with exit code $LASTEXITCODE"
        }
    }

    & $VenvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) {
        throw "pip upgrade failed with exit code $LASTEXITCODE"
    }

    & $VenvPython -m pip install -r $RequirementsPath
    if ($LASTEXITCODE -ne 0) {
        throw "Dependency installation failed with exit code $LASTEXITCODE"
    }

    $FreezeOutput = & $VenvPython -m pip freeze
    if ($LASTEXITCODE -ne 0) {
        throw "Dependency lock generation failed with exit code $LASTEXITCODE"
    }
    $FreezeOutput | Set-Content -LiteralPath $LockPath -Encoding utf8

    & $VenvPython $VerifierPath
    if ($LASTEXITCODE -ne 0) {
        throw "Environment verification failed with exit code $LASTEXITCODE"
    }
}
finally {
    if ($TranscriptStarted) {
        Stop-Transcript | Out-Null
    }
}
```

## `experiments/test_environment_structure.py`

```python
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common.parameter_schema import load_parameter_record


NOTES_ROOT = Path(__file__).resolve().parents[1]
EXPERIMENTS_ROOT = NOTES_ROOT / "experiments"
REQUIRED_STAGES = (
    "Stage 1 — Present the complete equation and conditions",
    "Stage 2 — Solve and calculate the allowed modes",
    "Stage 3 — Define the photon and calculate its amplitudes",
    "Stage 4 — Generate the required pictures",
    "Stage 5 — Study parameters and determine function",
)
CASES = (
    ("ch01_single_waveguide/slab", "1B"),
    ("ch01_single_waveguide/rectangular", "1C"),
    ("ch01_single_waveguide/triangular", "1D"),
    ("ch02_two_waveguides/uniform_pair", "2A"),
)


class EnvironmentStructureTest(unittest.TestCase):
    def test_authoritative_notes_remain_at_root(self):
        self.assertTrue((NOTES_ROOT / "notes.md").is_file())
        self.assertTrue((NOTES_ROOT / "notes_experiment.md").is_file())

    def test_environment_declarations_exist(self):
        for relative in (
            "README.md",
            "environment/README.md",
            "environment/requirements-win.txt",
        ):
            self.assertTrue((EXPERIMENTS_ROOT / relative).is_file(), relative)

    def test_direct_dependencies_are_declared(self):
        text = (EXPERIMENTS_ROOT / "environment/requirements-win.txt").read_text(
            encoding="utf-8"
        ).lower()
        for name in (
            "numpy", "scipy", "matplotlib", "pillow", "shapely",
            "gmsh", "meshio", "scikit-fem", "femwell", "pytest",
        ):
            self.assertIn(name, text)

    def test_setup_script_bootstraps_only_a_safe_local_environment(self):
        """Reject a missing setup entry point or one that can escape local scope."""
        text = (EXPERIMENTS_ROOT / "environment/setup_environment.ps1").read_text(
            encoding="utf-8"
        )
        for required in (
            "$PSScriptRoot",
            ".venv",
            "-m venv",
            "requirements-win.txt",
            "requirements-win.lock",
            "verify_environment.py",
            "Start-Transcript",
        ):
            self.assertIn(required, text)
        for forbidden in ("--user", "Remove-Item", "wsl"):
            self.assertNotIn(forbidden, text)

    def test_planned_source_and_asset_directories_exist(self):
        for relative in (
            "ch01_single_waveguide/slab",
            "ch01_single_waveguide/rectangular",
            "ch01_single_waveguide/triangular",
            "ch02_two_waveguides/uniform_pair",
        ):
            self.assertTrue((EXPERIMENTS_ROOT / relative).is_dir(), relative)
        for relative in (
            "ch01/slab/README.md",
            "ch01/rectangular/README.md",
            "ch01/triangular/README.md",
            "ch02/uniform_pair/README.md",
        ):
            self.assertTrue(
                (NOTES_ROOT / "assets" / "experiments" / relative).is_file(),
                relative,
            )

    def test_planned_experiment_records_and_scaffolds_are_complete(self):
        for relative, experiment_id in CASES:
            experiment_dir = EXPERIMENTS_ROOT / relative
            record = load_parameter_record(experiment_dir / "baseline_parameters.json")
            self.assertEqual(record["experiment_id"], experiment_id)
            self.assertEqual(record["status"], "planned")

            text = (experiment_dir / "README.md").read_text(encoding="utf-8")
            positions = [text.index(stage) for stage in REQUIRED_STAGES]
            self.assertEqual(positions, sorted(positions))


if __name__ == "__main__":
    unittest.main()
```

## Latest verification evidence

Report: `experiments/environment/logs/verify-20260816T170700640046Z.json`

```json
{
  "dependencies": {
    "numpy": "2.5.2",
    "scipy": "1.18.0",
    "matplotlib": "3.11.1",
    "PIL": "12.3.0",
    "shapely": "2.1.2",
    "gmsh": "4.15.2",
    "meshio": "5.3.5",
    "skfem": "12.0.2",
    "femwell": "0.1.12",
    "pytest": "9.1.1"
  },
  "smoke": {
    "status": "smoke-test",
    "research_experiment": false,
    "mesh_path": "D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\environment\\logs\\smoke-20260816T170700640046Z\\smoke_mesh.msh",
    "triangle_count": 1016,
    "effective_index": 1.6875712301153192,
    "inputs": {
      "core_width_um": 1.0,
      "core_height_um": 0.5,
      "core_index": 2.0,
      "cladding_width_um": 4.0,
      "cladding_height_um": 4.0,
      "cladding_index": 1.44,
      "wavelength_um": 1.55,
      "core_resolution_um": 0.08,
      "default_resolution_max_um": 0.4
    }
  }
}
```

Latest transcript: `experiments/environment/logs/setup-20260816T180042696.txt`.
It has a normal `PowerShell transcript end` footer at `20260816180538` and no
terminating-error text. `requirements-win.lock` contains all ten direct
distributions and their exact versions shown above.
