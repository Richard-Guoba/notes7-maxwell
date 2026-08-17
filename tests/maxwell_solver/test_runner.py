from __future__ import annotations

import json
from pathlib import Path

import pytest


def _runner():
    from experiments.maxwell_solver import runner

    return runner


@pytest.mark.parametrize(
    ("analysis_type", "environment", "module"),
    [
        (
            "analytic_mode",
            "maxwell-2d",
            "experiments.maxwell_solver.backends.analytic",
        ),
        (
            "waveguide_mode_2d",
            "maxwell-2d",
            "experiments.maxwell_solver.backends.femwell_2d",
        ),
        (
            "coupled_waveguide_mode_2d",
            "maxwell-2d",
            "experiments.maxwell_solver.backends.femwell_2d",
        ),
        (
            "cavity_eigenmode_3d",
            "maxwell-3d",
            "experiments.maxwell_solver.backends.dolfinx_3d",
        ),
    ],
)
def test_dispatch_is_deterministic(
    tmp_path: Path, analysis_type: str, environment: str, module: str
) -> None:
    command = _runner().environment_for_analysis(analysis_type, tmp_path)

    assert command.python == tmp_path / ".environments" / environment / "bin" / "python"
    assert command.module == module


def test_unknown_analysis_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unsupported analysis_type: fdtd"):
        _runner().environment_for_analysis("fdtd", tmp_path)


def test_run_backend_uses_explicit_python_cwd_and_pythonpath(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    python = tmp_path / ".environments" / "maxwell-2d" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(
        "#!/bin/sh\n"
        "printf '{\"cwd\":\"%s\",\"pythonpath\":\"%s\","
        "\"arg1\":\"%s\",\"arg2\":\"%s\",\"arg3\":\"%s\"}' "
        '"$PWD" "$PYTHONPATH" "$1" "$2" "$3"\n',
        encoding="utf-8",
    )
    python.chmod(0o755)
    notes_root = tmp_path / "notes" / "07_photon_modes_waveguides_and_loss"
    notes_root.mkdir(parents=True)
    request = tmp_path / "request.json"
    request.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", "/untrusted/ambient/path")

    completed = _runner().run_backend(
        request, "analytic_mode", project_root=tmp_path
    )

    record = json.loads(completed.stdout)
    assert completed.returncode == 0
    assert record == {
        "cwd": str(tmp_path),
        "pythonpath": str(notes_root),
        "arg1": "-m",
        "arg2": "experiments.maxwell_solver.backends.analytic",
        "arg3": "--request",
    }


def test_run_backend_rejects_missing_environment(tmp_path: Path) -> None:
    request = tmp_path / "request.json"
    request.write_text("{}", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="environment Python is missing"):
        _runner().run_backend(request, "analytic_mode", project_root=tmp_path)

