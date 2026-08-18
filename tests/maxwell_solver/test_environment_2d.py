"""Integration contract for the isolated Linux FEMWELL environment."""

from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENVIRONMENT_ROOT = PROJECT_ROOT / ".environments" / "maxwell-2d"
ENVIRONMENT_PYTHON = ENVIRONMENT_ROOT / "bin" / "python"
VERIFIER = PROJECT_ROOT / "scripts" / "verify_maxwell_2d.py"
DECLARATIONS = PROJECT_ROOT / "environments" / "requirements-linux-2d.in"
SYSTEM_PACKAGES = PROJECT_ROOT / "environments" / "system-packages-linux-2d.txt"


def test_audit_writer_does_not_follow_a_planted_predictable_temp_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import verify_maxwell_2d

    output = tmp_path / "audit.json"
    victim = tmp_path / "victim.json"
    victim.write_text("preserve victim\n", encoding="utf-8")
    output.with_suffix(".json.tmp").symlink_to(victim)
    report = {
        "schema_version": 1,
        "status": "accepted",
        "smoke": {"triangle_count": 1, "effective_index": 1.5},
    }
    monkeypatch.setattr(verify_maxwell_2d, "verify_environment", lambda: report)

    assert verify_maxwell_2d.main(["--output", str(output)]) == 0
    assert victim.read_text(encoding="utf-8") == "preserve victim\n"
    assert not output.is_symlink()
    assert json.loads(output.read_text(encoding="utf-8")) == report


def test_audit_writer_never_creates_parents_through_an_ancestor_symlink(
    tmp_path: Path,
) -> None:
    from scripts import verify_maxwell_2d

    victim = tmp_path / "victim"
    victim.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(victim, target_is_directory=True)
    output = linked / "new-parent" / "audit.json"

    with pytest.raises(ValueError, match="link"):
        verify_maxwell_2d._write_audit(
            output,
            {
                "schema_version": 1,
                "status": "accepted",
                "smoke": {"triangle_count": 1, "effective_index": 1.5},
            },
        )

    assert tuple(victim.iterdir()) == ()


def test_audit_writer_rejects_frozen_notes_output_without_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import verify_maxwell_2d

    frozen = tmp_path / "frozen-notes"
    frozen.mkdir()
    marker = frozen / "marker.txt"
    marker.write_text("immutable\n", encoding="utf-8")
    monkeypatch.setattr(verify_maxwell_2d, "NOTES_ROOT", frozen)

    with pytest.raises(ValueError, match="frozen Notes"):
        verify_maxwell_2d._write_audit(
            frozen / "audit.json",
            {
                "schema_version": 1,
                "status": "accepted",
                "smoke": {"triangle_count": 1, "effective_index": 1.5},
            },
        )

    assert tuple(path.name for path in frozen.iterdir()) == ("marker.txt",)
    assert marker.read_text(encoding="utf-8") == "immutable\n"


def test_direct_dependencies_are_exact_and_include_the_local_project():
    declarations = {
        line.strip()
        for line in DECLARATIONS.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert declarations == {
        "numpy==2.5.2",
        "scipy==1.18.0",
        "matplotlib==3.11.1",
        "pillow==12.3.0",
        "shapely==2.1.2",
        "gmsh==4.15.2",
        "meshio==5.3.5",
        "scikit-fem==12.0.2",
        "femwell==0.1.12",
        "pytest==9.1.1",
        "build==1.3.0",
        "pip-tools==7.5.2",
        "pip==25.3",
        "-e .",
    }


def test_gmsh_runtime_libraries_are_exact_and_rootless():
    declarations = {
        line.strip()
        for line in SYSTEM_PACKAGES.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert declarations == {
        "libopengl0=1.7.0-1build1",
        "libglu1-mesa=9.0.2-1.1build1",
    }


@pytest.fixture(scope="module")
def environment_audit(tmp_path_factory):
    assert ENVIRONMENT_PYTHON.is_file(), (
        f"missing isolated interpreter: {ENVIRONMENT_PYTHON}; "
        "run scripts/bootstrap_maxwell_2d.sh"
    )
    output = tmp_path_factory.mktemp("maxwell-2d-audit") / "audit.json"
    completed = subprocess.run(
        [str(ENVIRONMENT_PYTHON), str(VERIFIER), "--output", str(output)],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=300,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return json.loads(output.read_text(encoding="utf-8"))


def test_environment_uses_python_312_and_locked_femwell(environment_audit):
    assert environment_audit["status"] == "accepted"
    assert environment_audit["python"]["version_info"][:2] == [3, 12]
    assert environment_audit["python"]["executable"] == "system:usr/bin/python3.12"
    assert environment_audit["python"]["prefix"] == "environment:maxwell-2d"
    assert environment_audit["dependencies"]["femwell"] == "0.1.12"


def test_environment_runs_mesh_and_eigenmode_smokes(environment_audit):
    smoke = environment_audit["smoke"]
    assert smoke["triangle_count"] > 0
    assert math.isfinite(smoke["effective_index"])
    assert 1.44 < smoke["effective_index"] < 2.0
    assert set(environment_audit["runtime_libraries"]) == {
        "libOpenGL.so.0",
        "libGLU.so.1",
    }


def test_direct_packages_resolve_only_inside_environment_or_project(environment_audit):
    for package, raw_path in environment_audit["module_paths"].items():
        assert raw_path.startswith(("environment:", "project:")), (
            f"{package} has no portable isolated-environment role: {raw_path}"
        )
        assert not raw_path.startswith(("/home/", "/tmp/", "/mnt/"))


def test_visualization_package_imports_without_dolfinx_or_basix_in_2d_environment():
    completed = subprocess.run(
        [
            str(ENVIRONMENT_PYTHON),
            "-c",
            (
                "import experiments.maxwell_solver.visualization as v; "
                "assert callable(v.render_2d); "
                "assert 'dolfinx' not in __import__('sys').modules; "
                "assert 'basix' not in __import__('sys').modules"
            ),
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=60,
        env={"PYTHONNOUSERSITE": "1"},
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
