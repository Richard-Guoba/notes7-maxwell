"""Explicit cross-environment execution for Maxwell solver backends."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess


_MODULES = {
    "analytic_mode": "experiments.maxwell_solver.backends.analytic",
    "waveguide_mode_2d": "experiments.maxwell_solver.backends.femwell_2d",
    "coupled_waveguide_mode_2d": "experiments.maxwell_solver.backends.femwell_2d",
    "cavity_eigenmode_3d": "experiments.maxwell_solver.backends.dolfinx_3d",
}


@dataclass(frozen=True)
class EnvironmentCommand:
    """The absolute interpreter and module assigned to an analysis type."""

    python: Path
    module: str


def environment_for_analysis(
    analysis_type: str, project_root: Path
) -> EnvironmentCommand:
    """Resolve an analysis type without consulting the ambient environment."""
    try:
        module = _MODULES[analysis_type]
    except KeyError as error:
        raise ValueError(f"unsupported analysis_type: {analysis_type}") from error
    environment = "maxwell-3d" if analysis_type == "cavity_eigenmode_3d" else "maxwell-2d"
    return EnvironmentCommand(
        python=project_root / ".environments" / environment / "bin" / "python",
        module=module,
    )


def run_backend(
    request: Path,
    analysis_type: str,
    *,
    project_root: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a backend with an explicit interpreter, module, cwd, and PYTHONPATH."""
    if project_root is None:
        project_root = Path(__file__).resolve().parents[4]
    project_root = project_root.resolve(strict=True)
    request = request.resolve(strict=True)
    command = environment_for_analysis(analysis_type, project_root)
    if not command.python.is_file():
        raise FileNotFoundError(f"environment Python is missing: {command.python}")

    notes_root = project_root / "notes" / "07_photon_modes_waveguides_and_loss"
    environment = {
        "LC_ALL": "C.UTF-8",
        "MPLBACKEND": "Agg",
        "PYTHONNOUSERSITE": "1",
        "PYTHONPATH": str(notes_root),
    }
    return subprocess.run(
        [
            str(command.python),
            "-m",
            command.module,
            "--request",
            str(request),
        ],
        cwd=project_root,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
