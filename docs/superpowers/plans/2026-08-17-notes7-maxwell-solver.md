# Notes 7 Maxwell Solver Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (- [ ]) syntax for tracking.

**Goal:** Deliver a reproducible WSL-native Maxwell FEM application that preserves the completed Windows Notes 7 work, exposes one CLI for analytic, 2D FEMWELL, and 3D DOLFINx analyses, and publishes results only after numerical acceptance gates pass.

**Architecture:** Keep the completed Notes 7 experiment drivers unchanged and add a thin experiments.maxwell_solver orchestration package around them. A Python 3.12 2D environment owns analytic and FEMWELL work, while a separate matched complex-scalar DOLFINx/PETSc/SLEPc environment executes the 3D backend through an explicit subprocess protocol. Serializable case/result models, validation gates, fingerprinted artifacts, and atomic publication form the backend-neutral boundary.

**Tech Stack:** Python 3.12, NumPy, SciPy, Matplotlib, Pillow, Shapely, Gmsh, meshio, scikit-fem, FEMWELL 0.1.12, pytest, DOLFINx 0.11.0.post0, complex PETSc/petsc4py, complex SLEPc/slepc4py, mpi4py, MPICH, PyVista, JSON, NPZ, XDMF, VTK, Bash, Conda.

## Global Constraints

- Treat D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss as read-only; never modify, delete, rename, chmod, or publish into it from WSL.
- Work only in /home/guoba/projects/summer-research; do not run numerical builds or simulations from /mnt/d.
- Exclude Windows .venv directories, __pycache__, caches, installation logs, .tmp, tmp, _temporary, and task9-2a-* directories from the imported working tree.
- Preserve source, notes, baseline parameter files, tests, and accepted 1A, 1B, 1C, 1D, and 2A reference artifacts and record their source SHA-256 values before changing imported bytes.
- Use Python 3.12 for both environments; do not install project packages globally or with --user.
- Pin FEMWELL 0.1.12 in the 2D environment and record the fully resolved Linux package set, Python implementation, BLAS/LAPACK provider, Gmsh, OS, CPU architecture, and setup command history.
- Keep the 3D environment separate and use one MPI implementation; PETSc.ScalarType must be complex and SLEPc must import against the same PETSc.
- A required 3D comparison uses at most 250,000 degrees of freedom and at most two MPI processes.
- Report available CPU and memory before selecting numerical defaults; do not edit .wslconfig, WSL memory, swap, or other system settings.
- Power-normalization error must be below 1e-6; generalized-eigenpair residual below 1e-8; effective-index difference below 1e-3; probability closure error below 1e-3; tracked-mode overlap at least 0.80; analytic 1B targets within 1e-5; applicable 2A localized-basis quantities below 1e-3.
- The 3D cavity fine-mesh frequency error must be below 2 percent, lower than coarse error, have algebraic residual below 1e-8, and serial/two-process eigenfrequency relative difference below 1e-8.
- Unsupported analyses fail explicitly; no backend may silently replace the requested physical problem.
- Failed or unaccepted runs cannot replace accepted artifacts; all successful publication uses a fingerprinted directory and atomic promotion.
- Preserve unrelated repositories and user changes under /home/guoba/code/summer-research.

## File Map

The imported Notes 7 directory remains at notes/07_photon_modes_waveguides_and_loss. New orchestration code lives beneath its existing experiments package:

- experiments/maxwell_solver/model.py — immutable, serializable case and result types.
- experiments/maxwell_solver/schema.py — versioned JSON parsing, unit conversion, default materialization, and semantic validation.
- experiments/maxwell_solver/backend_registry.py — capability declarations and deterministic backend selection.
- experiments/maxwell_solver/runner.py — explicit cross-environment subprocess protocol.
- experiments/maxwell_solver/cli.py — check, solve, converge, plot, verify-environment, and list-backends commands.
- experiments/maxwell_solver/backends/analytic.py — circular and slab analytic adapters.
- experiments/maxwell_solver/backends/femwell_2d.py — unchanged 1B–2A driver adapters.
- experiments/maxwell_solver/backends/dolfinx_3d.py — rectangular PEC cavity eigensolver.
- experiments/maxwell_solver/validation/ — residual, convergence, normalization, and reference-regression gates.
- experiments/maxwell_solver/visualization/ — backend-neutral 2D plots and 3D XDMF/VTK/PyVista exports.
- experiments/maxwell_solver/artifacts/ — canonical records, manifests, cache fingerprints, staging, and atomic publication.
- cases/ — locked, versioned 1A–2A and 3D cavity case JSON files.
- environments/ — 2D declarations/lock/audit and 3D Conda declaration/explicit lock/audit.
- scripts/ — idempotent bootstrap, verification, and launcher scripts.
- tests/maxwell_solver/ — unit, CLI, adapter, regression, publication, and 3D smoke tests.
- assets/experiments/wsl_validation/ — immutable fingerprinted Linux results, separate from imported Windows references.
- docs/reports/ — environment, cross-platform regression, 3D cavity, limitations, and release reports.

---

### Task 1: Frozen Windows Snapshot and Provenance

**Files:**
- Create: .gitignore
- Create: tools/import_notes7_snapshot.py
- Create: tests/test_import_notes7_snapshot.py
- Create: manifests/windows-notes7-source.sha256.json
- Import: notes/07_photon_modes_waveguides_and_loss/**
- Preserve: docs/superpowers/specs/2026-08-17-wsl-notes7-maxwell-solver-design.md

**Interfaces:**
- Consumes: source path and destination path supplied as absolute pathlib.Path objects.
- Produces: import_snapshot(source: Path, destination: Path) -> dict[str, object] and a canonical manifest with schema_version, source_root, created_at_utc, exclusions, and entries containing path, size, sha256, and source_mode.

- [ ] **Step 1: Write snapshot filter and immutability tests**

~~~python
def test_snapshot_excludes_runtime_state(tmp_path):
    source = tmp_path / "source"
    (source / "experiments/environment/.venv").mkdir(parents=True)
    (source / "experiments/environment/.venv/ignored").write_text("x")
    (source / "experiments/common").mkdir(parents=True)
    (source / "experiments/common/model.py").write_text("kept")
    destination = tmp_path / "destination"

    manifest = import_snapshot(source, destination)

    assert (destination / "experiments/common/model.py").read_text() == "kept"
    assert not (destination / "experiments/environment/.venv").exists()
    assert [entry["path"] for entry in manifest["entries"]] == [
        "experiments/common/model.py"
    ]

def test_snapshot_does_not_change_source_metadata(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    artifact = source / "accepted.json"
    artifact.write_text('{"status":"accepted"}')
    before = (artifact.stat().st_mode, artifact.stat().st_mtime_ns, artifact.read_bytes())

    import_snapshot(source, tmp_path / "destination")

    after = (artifact.stat().st_mode, artifact.stat().st_mtime_ns, artifact.read_bytes())
    assert after == before
~~~

- [ ] **Step 2: Run the tests and verify the import function is absent**

Run: python -m pytest tests/test_import_notes7_snapshot.py -v  
Expected: FAIL during import because tools.import_notes7_snapshot does not exist.

- [ ] **Step 3: Implement sorted read-only hashing and copy**

~~~python
EXCLUDED_PARTS = {
    ".venv", "__pycache__", ".pytest_cache", ".tmp", "tmp", "_temporary"
}

def included(relative: Path) -> bool:
    return not any(
        part in EXCLUDED_PARTS or part.startswith("task9-2a-")
        for part in relative.parts
    ) and not (
        relative.parts[:3] == ("experiments", "environment", "logs")
    )

def import_snapshot(source: Path, destination: Path) -> dict[str, object]:
    source = source.resolve(strict=True)
    if destination.exists() and any(destination.iterdir()):
        raise FileExistsError(f"snapshot destination is not empty: {destination}")
    entries = []
    for item in sorted(source.rglob("*"), key=lambda p: p.relative_to(source).as_posix()):
        relative = item.relative_to(source)
        if item.is_symlink():
            raise RuntimeError(f"source link is not allowed: {relative}")
        if not item.is_file() or not included(relative):
            continue
        data = item.read_bytes()
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        entries.append({
            "path": relative.as_posix(),
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "source_mode": stat.S_IMODE(item.stat().st_mode),
        })
    return {
        "schema_version": 1,
        "source_root": str(source),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "exclusions": sorted(EXCLUDED_PARTS),
        "entries": entries,
    }
~~~

The command entry point writes JSON with sort_keys=True, indent=2, and allow_nan=False. It verifies every destination hash against the in-memory manifest before returning.

- [ ] **Step 4: Run the unit tests and a dry inventory**

Run: python -m pytest tests/test_import_notes7_snapshot.py -v  
Expected: PASS.

Run: python tools/import_notes7_snapshot.py --source "/mnt/d/Desktop/summer research/notes/07_photon_modes_waveguides_and_loss" --destination /tmp/notes7-import-dry --manifest /tmp/notes7-import-dry.json --dry-run  
Expected: exit 0, report 366 included files, list excluded categories, and perform no writes below the source.

- [ ] **Step 5: Import once, verify hashes, and commit the baseline**

Run: python tools/import_notes7_snapshot.py --source "/mnt/d/Desktop/summer research/notes/07_photon_modes_waveguides_and_loss" --destination notes/07_photon_modes_waveguides_and_loss --manifest manifests/windows-notes7-source.sha256.json  
Expected: every accepted 1A–2A JSON/NPZ/mesh/PNG artifact appears in the manifest and re-hashes identically in the Linux destination.

Run: git diff --check  
Run: git add .gitignore tools tests manifests notes docs/superpowers/specs  
Run: git commit -m "chore: import frozen Notes 7 baseline"

### Task 2: Python Packaging, Environment Dispatch, and Launcher

**Files:**
- Create: pyproject.toml
- Create: bin/notes7-maxwell
- Create: scripts/notes7_maxwell_env.sh
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/__init__.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/runner.py
- Create: tests/maxwell_solver/test_runner.py

**Interfaces:**
- Consumes: analysis type and a JSON request path.
- Produces: environment_for_analysis(analysis_type: str) -> EnvironmentCommand and run_backend(request: Path, analysis_type: str) -> subprocess.CompletedProcess[str].

- [ ] **Step 1: Write explicit dispatch tests**

~~~python
def test_3d_dispatch_never_uses_ambient_path(project_root):
    command = environment_for_analysis("cavity_eigenmode_3d", project_root)
    assert command.python == project_root / ".environments/maxwell-3d/bin/python"
    assert command.module == "experiments.maxwell_solver.backends.dolfinx_3d"

def test_2d_dispatch_uses_2d_python(project_root):
    command = environment_for_analysis("waveguide_mode_2d", project_root)
    assert command.python == project_root / ".environments/maxwell-2d/bin/python"
~~~

- [ ] **Step 2: Verify the tests fail**

Run: python -m pytest tests/maxwell_solver/test_runner.py -v  
Expected: FAIL because runner.py is missing.

- [ ] **Step 3: Implement the immutable command boundary**

~~~python
@dataclass(frozen=True)
class EnvironmentCommand:
    python: Path
    module: str

_MODULES = {
    "analytic_mode": "experiments.maxwell_solver.backends.analytic",
    "waveguide_mode_2d": "experiments.maxwell_solver.backends.femwell_2d",
    "coupled_waveguide_mode_2d": "experiments.maxwell_solver.backends.femwell_2d",
    "cavity_eigenmode_3d": "experiments.maxwell_solver.backends.dolfinx_3d",
}

def environment_for_analysis(analysis_type: str, project_root: Path) -> EnvironmentCommand:
    try:
        module = _MODULES[analysis_type]
    except KeyError as error:
        raise ValueError(f"unsupported analysis_type: {analysis_type}") from error
    name = "maxwell-3d" if analysis_type == "cavity_eigenmode_3d" else "maxwell-2d"
    python = project_root / ".environments" / name / "bin" / "python"
    return EnvironmentCommand(python=python, module=module)
~~~

run_backend invokes only the resolved absolute executable with check=False, shell=False, cwd set to the native project root, and PYTHONPATH set to the imported Notes 7 root.

- [ ] **Step 4: Add packaging and launcher smoke checks**

pyproject.toml configures setuptools package discovery from notes/07_photon_modes_waveguides_and_loss and declares the console script notes7-maxwell = experiments.maxwell_solver.cli:main. bin/notes7-maxwell resolves its own project root, selects .environments/maxwell-2d/bin/python, and executes the CLI module without sourcing an activation script.

Run: bash -n bin/notes7-maxwell scripts/notes7_maxwell_env.sh  
Run: python -m pytest tests/maxwell_solver/test_runner.py -v  
Expected: PASS.

- [ ] **Step 5: Commit**

Run: git add pyproject.toml bin scripts notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver tests/maxwell_solver/test_runner.py  
Run: git commit -m "feat: add explicit Maxwell environment dispatch"

### Task 3: Versioned Case Schema and Serializable Models

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/model.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/schema.py
- Create: tests/maxwell_solver/test_schema.py
- Create: docs/maxwell-case-schema.md

**Interfaces:**
- Produces: load_case(path: Path) -> MaxwellCase, validate_case(data: Mapping[str, object]) -> MaxwellCase, Quantity.to_si() -> float, MaxwellCase.materialized_record() -> dict[str, object].
- MaxwellCase fields: schema_version, case_id, analysis_type, geometry, materials, wavelength, boundary_conditions, source, solver, outputs, acceptance.

- [ ] **Step 1: Write validation tests for units, complex values, and unsupported requests**

~~~python
def test_case_materializes_defaults(valid_analytic_case):
    case = validate_case(valid_analytic_case)
    record = case.materialized_record()
    assert record["solver"]["profile"] == "production"
    assert record["wavelength"]["vacuum"]["unit"] == "um"

def test_dimension_without_unit_is_rejected(valid_analytic_case):
    valid_analytic_case["geometry"]["radius"] = {"value": 4.1}
    with pytest.raises(CaseValidationError, match="geometry.radius.unit"):
        validate_case(valid_analytic_case)

def test_complex_value_requires_real_and_imaginary(valid_analytic_case):
    valid_analytic_case["source"]["amplitude"] = {"real": 1.0}
    with pytest.raises(CaseValidationError, match="source.amplitude.imag"):
        validate_case(valid_analytic_case)
~~~

- [ ] **Step 2: Run the focused tests**

Run: python -m pytest tests/maxwell_solver/test_schema.py -v  
Expected: FAIL because model.py and schema.py are absent.

- [ ] **Step 3: Implement strict model conversion**

~~~python
@dataclass(frozen=True)
class Quantity:
    value: float
    unit: str

    def to_si(self) -> float:
        factors = {"m": 1.0, "mm": 1e-3, "um": 1e-6, "nm": 1e-9,
                   "Hz": 1.0, "GHz": 1e9, "THz": 1e12, "1": 1.0}
        try:
            return self.value * factors[self.unit]
        except KeyError as error:
            raise CaseValidationError(f"unsupported unit: {self.unit}") from error
~~~

validate_case requires exactly schema_version 1, a safe case_id matching [a-z0-9][a-z0-9_-]*, one registered analysis type, explicit boundary conditions, finite material values, positive geometric lengths/frequency or wavelength, and dictionaries for all top-level sections. JSON parsing rejects NaN and Infinity.

- [ ] **Step 4: Verify unit and schema behavior**

Run: python -m pytest tests/maxwell_solver/test_schema.py -v  
Expected: PASS.

Run: python -m experiments.maxwell_solver.cli check tests/fixtures/cases/invalid_missing_unit.json  
Expected: nonzero exit with stage=input-validation and the exact missing path.

- [ ] **Step 5: Commit**

Run: git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/model.py notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/schema.py tests/maxwell_solver/test_schema.py docs/maxwell-case-schema.md  
Run: git commit -m "feat: validate versioned Maxwell cases"

### Task 4: Backend Registry and CLI Contract

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backend_registry.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/cli.py
- Create: tests/maxwell_solver/test_backend_registry.py
- Create: tests/maxwell_solver/test_cli.py

**Interfaces:**
- Produces: backend_for(case: MaxwellCase) -> BackendSpec, list_backends() -> tuple[BackendSpec, ...], main(argv: Sequence[str] | None = None) -> int.
- BackendSpec fields: name, analysis_types, environment, research_capable, module.

- [ ] **Step 1: Write deterministic registry and CLI tests**

~~~python
@pytest.mark.parametrize(("analysis_type", "backend"), [
    ("analytic_mode", "scipy-analytic"),
    ("waveguide_mode_2d", "femwell-2d"),
    ("coupled_waveguide_mode_2d", "femwell-2d"),
    ("cavity_eigenmode_3d", "dolfinx-3d"),
])
def test_backend_selection(analysis_type, backend, case_factory):
    assert backend_for(case_factory(analysis_type)).name == backend

def test_cli_rejects_unknown_analysis(tmp_path, capsys):
    path = tmp_path / "case.json"
    path.write_text(json.dumps(valid_case(analysis_type="fdtd")))
    assert main(["check", str(path)]) == 2
    assert "unsupported analysis_type" in capsys.readouterr().err
~~~

- [ ] **Step 2: Verify failure**

Run: python -m pytest tests/maxwell_solver/test_backend_registry.py tests/maxwell_solver/test_cli.py -v  
Expected: FAIL because registry and CLI are absent.

- [ ] **Step 3: Implement subcommands and structured errors**

argparse defines solve CASE, check CASE, converge CASE, plot RESULT_DIRECTORY, verify-environment with optional --analysis-type, and list-backends. Every exception becomes a one-line human message on stderr plus an error JSON record containing schema_version, status=failed, stage, error_type, message, case_id when available, and timestamp_utc. check never meshes or solves.

- [ ] **Step 4: Run CLI contract checks**

Run: python -m pytest tests/maxwell_solver/test_backend_registry.py tests/maxwell_solver/test_cli.py -v  
Expected: PASS.

Run: bin/notes7-maxwell list-backends  
Expected: four analysis types, their exact backend, and 2D/3D environment names.

- [ ] **Step 5: Commit**

Run: git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backend_registry.py notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/cli.py tests/maxwell_solver  
Run: git commit -m "feat: expose Maxwell CLI and backend registry"

### Task 5: Fingerprints, Run Records, and Atomic Publication

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/artifacts/__init__.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/artifacts/records.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/artifacts/publication.py
- Create: tests/maxwell_solver/test_records.py
- Create: tests/maxwell_solver/test_publication.py

**Interfaces:**
- Produces: case_fingerprint(case, backend_versions) -> str, build_manifest(run_dir, case_fingerprint) -> dict, publish_accepted(staging: Path, root: Path, case_id: str, fingerprint: str) -> Path.
- Manifest entries include path, sha256, size, format, physical_meaning, units, and case_fingerprint.

- [ ] **Step 1: Write canonical-hash and rollback tests**

~~~python
def test_case_fingerprint_ignores_json_key_order(case_dict):
    first = case_fingerprint(case_dict, {"numpy": "2.5.2"})
    second = case_fingerprint(dict(reversed(case_dict.items())), {"numpy": "2.5.2"})
    assert first == second

def test_failed_validation_preserves_existing_acceptance(tmp_path):
    accepted = tmp_path / "case" / "fingerprint"
    accepted.mkdir(parents=True)
    (accepted / "result.json").write_text('{"status":"accepted"}')
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "result.json").write_text('{"status":"failed"}')

    with pytest.raises(PublicationError):
        publish_accepted(staging, tmp_path, "case", "fingerprint")

    assert json.loads((accepted / "result.json").read_text())["status"] == "accepted"

def test_cache_invalidates_on_physical_or_backend_change(case_dict):
    original = case_fingerprint(case_dict, {"femwell": "0.1.12"})
    changed = copy.deepcopy(case_dict)
    changed["wavelength"]["vacuum"]["value"] = 1.56
    assert case_fingerprint(changed, {"femwell": "0.1.12"}) != original
    assert case_fingerprint(case_dict, {"femwell": "0.1.13"}) != original
~~~

- [ ] **Step 2: Run failing tests**

Run: python -m pytest tests/maxwell_solver/test_records.py tests/maxwell_solver/test_publication.py -v  
Expected: FAIL because artifact modules are absent.

- [ ] **Step 3: Implement canonical serialization and same-filesystem promotion**

Canonical JSON uses UTF-8, sort_keys=True, separators=(",", ":"), allow_nan=False. Cache lookup reuses a result only when the complete case fingerprint and backend-version fingerprint match; geometry, material, wavelength/frequency, boundary, mesh, solver, or backend changes invalidate it. Publication resolves every path, rejects links, junctions, non-flat staging members, and any destination outside assets/experiments/wsl_validation. It validates status before promotion, creates the final directory with os.replace on the same filesystem, and never deletes an existing accepted directory.

- [ ] **Step 4: Run publication tests including deliberate failures**

Run: python -m pytest tests/maxwell_solver/test_records.py tests/maxwell_solver/test_publication.py -v  
Expected: PASS.

- [ ] **Step 5: Commit**

Run: git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/artifacts tests/maxwell_solver/test_records.py tests/maxwell_solver/test_publication.py  
Run: git commit -m "feat: add fingerprinted atomic result publication"

### Task 6: Backend-Neutral Numerical Acceptance Gates

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/validation/__init__.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/validation/residuals.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/validation/normalization.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/validation/convergence.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/validation/regression.py
- Create: tests/maxwell_solver/test_validation.py

**Interfaces:**
- Produces: generalized_residual(Ax, Bx, eigenvalue) -> float, relative_error(value, reference) -> float, evaluate_gates(metrics, limits) -> AcceptanceReport, require_accepted(report) -> None.
- AcceptanceReport contains accepted, decisions, metrics, limits, and failures.

- [ ] **Step 1: Write exact boundary and deliberate-failure tests**

~~~python
def test_limits_are_strict():
    report = evaluate_gates(
        {"power_normalization_error": 1e-6},
        {"power_normalization_error": {"operator": "lt", "limit": 1e-6}},
    )
    assert not report.accepted

def test_overlap_uses_inclusive_lower_bound():
    report = evaluate_gates(
        {"tracked_mode_overlap": 0.80},
        {"tracked_mode_overlap": {"operator": "ge", "limit": 0.80}},
    )
    assert report.accepted

def test_generalized_residual():
    ax = np.array([2.0, 4.0])
    bx = np.array([1.0, 2.0])
    assert generalized_residual(ax, bx, 2.0) == pytest.approx(0.0)
~~~

- [ ] **Step 2: Verify tests fail**

Run: python -m pytest tests/maxwell_solver/test_validation.py -v  
Expected: FAIL because validation modules are missing.

- [ ] **Step 3: Implement finite metric validation and decisions**

generalized_residual returns norm(Ax - eigenvalue*Bx) divided by max(norm(Ax), abs(eigenvalue)*norm(Bx), machine epsilon). evaluate_gates rejects absent, NaN, and infinite metrics and records every decision rather than short-circuiting.

- [ ] **Step 4: Run the gate tests**

Run: python -m pytest tests/maxwell_solver/test_validation.py -v  
Expected: PASS.

- [ ] **Step 5: Commit**

Run: git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/validation tests/maxwell_solver/test_validation.py  
Run: git commit -m "feat: enforce Maxwell numerical acceptance gates"

### Task 7: Locked Analytic 1A and 1B Cases

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/__init__.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/analytic.py
- Create: cases/1a_circular_analytic.json
- Create: cases/1b_slab_analytic.json
- Create: tests/maxwell_solver/test_analytic_backend.py

**Interfaces:**
- Consumes: MaxwellCase with analysis_type=analytic_mode and geometry.kind in circular_step_index or symmetric_slab.
- Produces: solve(case: MaxwellCase) -> BackendResult with complex fields, roots, beta, n_eff, normalization, overlaps, metrics, and backend versions.

- [ ] **Step 1: Write reference tests from accepted artifacts**

~~~python
def test_1a_matches_accepted_reference(load_case):
    result = solve(load_case("cases/1a_circular_analytic.json"))
    assert result.metrics["V"] == pytest.approx(2.190064550298251, abs=1e-12)
    assert result.metrics["n_eff"] == pytest.approx(1.4468479282391995, abs=1e-12)
    assert result.metrics["root_residual"] < 1e-12

def test_1b_dimensionless_targets(load_case):
    result = solve(load_case("cases/1b_slab_analytic.json"))
    for key, target in ANALYTIC_TARGETS.items():
        assert abs(result.metrics[key] - target) < 1e-5
~~~

- [ ] **Step 2: Run and observe missing backend failure**

Run: python -m pytest tests/maxwell_solver/test_analytic_backend.py -v  
Expected: FAIL because analytic.py is absent.

- [ ] **Step 3: Adapt accepted solvers without rewriting equations**

For circular_step_index, import the completed generate_1a_figures analytic functions and pass only materialized case values. For symmetric_slab, import slab_analytic.py and run_1b.py helpers through documented public wrappers added without changing accepted default behavior. Normalize and phase-fix fields deterministically before constructing BackendResult.

- [ ] **Step 4: Run analytic checks and CLI solve**

Run: python -m pytest tests/maxwell_solver/test_analytic_backend.py -v  
Expected: PASS.

Run: bin/notes7-maxwell solve cases/1a_circular_analytic.json --output /tmp/notes7-1a  
Expected: accepted result.json, validation.json, environment.json, manifest.json, fields.npz, and required plots.

- [ ] **Step 5: Commit**

Run: git add cases notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends tests/maxwell_solver/test_analytic_backend.py  
Run: git commit -m "feat: expose accepted analytic Maxwell modes"

### Task 8: Reproducible Linux 2D Environment

**Files:**
- Create: environments/requirements-linux-2d.in
- Create: environments/requirements-linux-2d.lock
- Create: environments/linux-2d-audit.json
- Create: scripts/bootstrap_maxwell_2d.sh
- Create: scripts/verify_maxwell_2d.py
- Create: tests/maxwell_solver/test_environment_2d.py

**Interfaces:**
- Produces: /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python and verify_environment() -> dict with imports, versions, BLAS/LAPACK, Gmsh mesh smoke, FEMWELL eigenmode smoke, platform, CPU, and command history.

- [ ] **Step 1: Add declaration and verifier tests**

requirements-linux-2d.in contains exact direct declarations for numpy, scipy, matplotlib, pillow, shapely, gmsh, meshio, scikit-fem, femwell==0.1.12, pytest, build, pip-tools, and the local project. The test asserts Python 3.12, FEMWELL 0.1.12, finite smoke effective index, nonempty triangular mesh, and no package path outside the environment or project.

- [ ] **Step 2: Verify the test fails before bootstrap**

Run: python -m pytest tests/maxwell_solver/test_environment_2d.py -v  
Expected: FAIL with missing .environments/maxwell-2d/bin/python.

- [ ] **Step 3: Implement idempotent bootstrap**

bootstrap_maxwell_2d.sh creates the environment only at .environments/maxwell-2d using python3.12 -m venv, upgrades pip inside that environment, resolves requirements with pip-compile when the lock is absent or --refresh-lock is supplied, installs only through the explicit environment Python, installs the project editable, and retains a timestamped log. An existing incomplete environment causes a nonzero exit and is preserved for inspection.

- [ ] **Step 4: Bootstrap and verify**

Run: bash scripts/bootstrap_maxwell_2d.sh --refresh-lock  
Expected: exit 0 and a nonempty environments/requirements-linux-2d.lock.

Run: .environments/maxwell-2d/bin/python scripts/verify_maxwell_2d.py --output environments/linux-2d-audit.json  
Expected: status=accepted, femwell=0.1.12, mesh smoke passes, FEMWELL smoke passes.

Run: .environments/maxwell-2d/bin/python -m pytest tests/maxwell_solver/test_environment_2d.py -v  
Expected: PASS.

- [ ] **Step 5: Commit declarations and audit, not the environment**

Run: git add environments scripts tests/maxwell_solver/test_environment_2d.py .gitignore  
Run: git commit -m "build: lock and verify Linux Maxwell 2D environment"

### Task 9: FEMWELL Adapters and Locked 1B–2A Cases

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/femwell_2d.py
- Create: cases/1b_slab_fem.json
- Create: cases/1c_rectangular.json
- Create: cases/1d_triangular.json
- Create: cases/2a_uniform_pair.json
- Create: tests/maxwell_solver/test_femwell_adapter.py

**Interfaces:**
- Produces: solve(case: MaxwellCase, staging_dir: Path) -> BackendResult.
- Adapter mapping is exact: 1b_slab_fem -> run_1b.run, 1c_rectangular -> run_1c.run, 1d_triangular -> run_1d.run, 2a_uniform_pair -> run_2a.run.

- [ ] **Step 1: Write mapping, non-mutation, and unsupported-case tests**

~~~python
@pytest.mark.parametrize(("case_id", "module_name"), [
    ("1b_slab_fem", "experiments.ch01_single_waveguide.slab.run_1b"),
    ("1c_rectangular", "experiments.ch01_single_waveguide.rectangular.run_1c"),
    ("1d_triangular", "experiments.ch01_single_waveguide.triangular.run_1d"),
    ("2a_uniform_pair", "experiments.ch02_two_waveguides.uniform_pair.run_2a"),
])
def test_locked_adapter_mapping(case_id, module_name):
    assert driver_for_case(case_id).__name__ == module_name

def test_adapter_never_writes_reference_tree(case_1c, windows_reference_root):
    with pytest.raises(ValueError, match="read-only reference"):
        solve(case_1c, windows_reference_root)
~~~

- [ ] **Step 2: Run failing adapter tests**

Run: .environments/maxwell-2d/bin/python -m pytest tests/maxwell_solver/test_femwell_adapter.py -v  
Expected: FAIL because femwell_2d.py is absent.

- [ ] **Step 3: Implement temporary materialization and result translation**

The adapter converts the versioned case into the accepted driver's baseline parameter shape in a temporary directory below the WSL run staging area, calls run(parameters_path, output_dir, profile), validates the returned case identifier and accepted status, then translates accepted result keys into BackendResult. It never edits imported baseline JSON or imported reference artifacts.

- [ ] **Step 4: Run test-profile solves**

Run: .environments/maxwell-2d/bin/python -m pytest tests/maxwell_solver/test_femwell_adapter.py -v  
Expected: PASS.

Run: bin/notes7-maxwell solve cases/2a_uniform_pair.json --profile test --output /tmp/notes7-2a  
Expected: a computed result with even/odd supermodes, localized-basis metrics, coupling coefficient, transfer lengths, complete artifact manifest, and no write under /mnt/d.

- [ ] **Step 5: Commit**

Run: git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/femwell_2d.py cases tests/maxwell_solver/test_femwell_adapter.py  
Run: git commit -m "feat: adapt completed FEMWELL experiments to common CLI"

### Task 10: Cross-Platform 1A–2A Regression and 2D Visualization

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/visualization/__init__.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/visualization/fields_2d.py
- Create: tests/maxwell_solver/test_regression_2d.py
- Create: tests/maxwell_solver/test_visualization_2d.py
- Create: docs/reports/cross-platform-1a-2a.md

**Interfaces:**
- Produces: compare_reference(linux_result, windows_result, fields) -> AcceptanceReport and render_2d(result, output_dir) -> tuple[ArtifactRecord, ...].

- [ ] **Step 1: Write invariant-based comparison and plot inventory tests**

~~~python
def test_phase_invariant_field_overlap(reference_mode, phase_rotated_mode):
    phase_rotated_mode.field *= np.exp(1j * 0.73)
    comparison = compare_modes(reference_mode, phase_rotated_mode)
    assert comparison.absolute_overlap == pytest.approx(1.0, abs=1e-12)

def test_2d_plot_inventory(result_1c, tmp_path):
    names = {item.path.name for item in render_2d(result_1c, tmp_path)}
    assert {"geometry.png", "mesh.png", "electric_field.png",
            "magnetic_field.png", "intensity.png", "phase.png",
            "poynting_vector.png", "convergence.png"} <= names
~~~

- [ ] **Step 2: Run focused failures**

Run: .environments/maxwell-2d/bin/python -m pytest tests/maxwell_solver/test_regression_2d.py tests/maxwell_solver/test_visualization_2d.py -v  
Expected: FAIL because comparison and rendering functions are missing.

- [ ] **Step 3: Implement physical comparisons and signed plots**

Regression compares analytic roots, n_eff, beta, power, residuals, confinement, effective area, complex overlap magnitude after deterministic phase fixing, probability closure, 2A parity/localized Gram/reconstruction/coupling metrics, and artifact inventory. Rendering writes signed real and imaginary E/H components, phase with a cyclic colormap, magnitude-squared intensity, longitudinal Poynting flux, geometry/material outlines, mesh edges, source projections, and convergence thresholds.

- [ ] **Step 4: Run test and production regression**

Run: .environments/maxwell-2d/bin/python -m pytest tests/maxwell_solver/test_regression_2d.py tests/maxwell_solver/test_visualization_2d.py -v  
Expected: PASS.

Run: bin/notes7-maxwell converge cases/1b_slab_fem.json  
Run: bin/notes7-maxwell converge cases/1c_rectangular.json  
Run: bin/notes7-maxwell converge cases/1d_triangular.json  
Run: bin/notes7-maxwell converge cases/2a_uniform_pair.json  
Expected: all locked gates pass or the run remains computed-unaccepted with the exact failing metrics; no tolerance is weakened.

- [ ] **Step 5: Record evidence and commit**

docs/reports/cross-platform-1a-2a.md records case fingerprints, Windows manifest hashes, Linux environment hash, metric-by-metric results, artifact paths, failures if any, and exact commands.

Run: git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/visualization tests/maxwell_solver docs/reports assets/experiments/wsl_validation  
Run: git commit -m "test: qualify Notes 7 Linux FEM regressions"

### Task 11: Matched Complex DOLFINx Environment

**Files:**
- Create: environments/maxwell-3d.yml
- Create: environments/maxwell-3d-explicit.lock.txt
- Create: environments/linux-3d-audit.json
- Create: scripts/bootstrap_maxwell_3d.sh
- Create: scripts/verify_maxwell_3d.py
- Create: tests/maxwell_solver/test_environment_3d.py

**Interfaces:**
- Produces: .environments/maxwell-3d/bin/python and verify_environment(serial: bool) -> dict.
- The Conda environment pins Python 3.12, fenics-dolfinx 0.11.0.post0, matching complex petsc/petsc4py and slepc/slepc4py build strings, mpi4py, MPICH, Gmsh, meshio, NumPy, SciPy, PyVista, pytest.

- [ ] **Step 1: Write scalar/MPI consistency tests**

~~~python
def test_petsc_is_complex():
    from petsc4py import PETSc
    assert np.issubdtype(PETSc.ScalarType, np.complexfloating)

def test_dolfinx_and_slepc_share_petsc():
    import dolfinx
    from petsc4py import PETSc
    from slepc4py import SLEPc
    assert dolfinx.has_petsc4py
    assert PETSc.Sys.getVersion()[:2] == SLEPc.Sys.getVersion()[:2]
~~~

The MPI probe prints one JSON object on rank zero with size, PETSc version, SLEPc version, scalar type, and gathered ranks.

- [ ] **Step 2: Verify missing environment failure**

Run: python -m pytest tests/maxwell_solver/test_environment_3d.py -v  
Expected: FAIL because the 3D environment does not exist.

- [ ] **Step 3: Implement strict Conda bootstrap**

bootstrap_maxwell_3d.sh uses the existing Conda executable with --override-channels -c conda-forge and an explicit prefix at .environments/maxwell-3d. Package specs request petsc4py=*=*complex* and slepc4py=*=*complex* plus mpich; it refuses Open MPI packages in the solved prefix. After creation it writes conda list --explicit to environments/maxwell-3d-explicit.lock.txt and installs the local project without dependencies. If native resolution fails, it writes environments/linux-3d-native-failure.json with the command, exit status, stderr, timestamp, platform, and Conda version; it does not switch automatically. A stable official complex DOLFINx container may be added only after that evidence exists and its image digest and invocation are recorded.

- [ ] **Step 4: Create and verify serial plus two-process MPI**

Run: bash scripts/bootstrap_maxwell_3d.sh --refresh-lock  
Expected: exit 0 with DOLFINx 0.11.0.post0 and one MPI family.

Run: .environments/maxwell-3d/bin/python scripts/verify_maxwell_3d.py --output environments/linux-3d-audit.json  
Expected: complex scalar status accepted.

Run: .environments/maxwell-3d/bin/mpiexec -n 2 .environments/maxwell-3d/bin/python scripts/verify_maxwell_3d.py --mpi-probe  
Expected: one rank-zero record with size=2 and ranks [0, 1].

- [ ] **Step 5: Commit**

Run: git add environments scripts tests/maxwell_solver/test_environment_3d.py  
Run: git commit -m "build: lock complex DOLFINx Maxwell environment"

### Task 12: Analytic Rectangular PEC Cavity and Mesh Generation

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/cavity_reference.py
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/cavity_mesh.py
- Create: cases/3d_pec_cavity_te101.json
- Create: tests/maxwell_solver/test_cavity_reference.py
- Create: tests/maxwell_solver/test_cavity_mesh.py

**Interfaces:**
- Produces: cavity_frequency(lengths_m, mode_indices) -> float and build_cavity_mesh(case, level, communicator) -> CavityMesh.
- CavityMesh contains mesh, cell_tags, facet_tags, pec_facets, geometry metadata, level, and global cell count.

- [ ] **Step 1: Write analytic and mesh-boundary tests**

~~~python
def test_non_cubic_te101_frequency():
    lengths = (0.030, 0.019, 0.010)
    expected = 0.5 * scipy.constants.c * np.sqrt((1 / 0.030) ** 2 + (1 / 0.010) ** 2)
    assert cavity_frequency(lengths, (1, 0, 1)) == pytest.approx(expected)

def test_all_six_faces_are_pec(cavity_case):
    built = build_cavity_mesh(cavity_case, "coarse", MPI.COMM_SELF)
    assert set(np.unique(built.facet_tags.values)) == {1}
    assert built.global_cell_count > 0
~~~

- [ ] **Step 2: Verify failures in the 3D environment**

Run: .environments/maxwell-3d/bin/python -m pytest tests/maxwell_solver/test_cavity_reference.py tests/maxwell_solver/test_cavity_mesh.py -v  
Expected: FAIL because cavity modules are absent.

- [ ] **Step 3: Implement non-degenerate cavity and three mesh levels**

The locked case uses vacuum, spectrally isolated dimensions 30 mm by 19 mm by 10 mm, PEC on all six faces, target TE101, first-kind Nedelec order 1, and coarse/medium/fine characteristic sizes selected so the fine system remains at or below 250,000 global degrees of freedom. Gmsh generates tetrahedra on rank zero and DOLFINx distributes the mesh. A low-order analytic TE/TM spectrum check must prove that TE101 is unique with a relative gap above 4% to every enumerated competing mode.

- [ ] **Step 4: Run reference and mesh tests**

Run: .environments/maxwell-3d/bin/python -m pytest tests/maxwell_solver/test_cavity_reference.py tests/maxwell_solver/test_cavity_mesh.py -v  
Expected: PASS.

- [ ] **Step 5: Commit**

Run: git add cases notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/cavity_reference.py notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/cavity_mesh.py tests/maxwell_solver/test_cavity_reference.py tests/maxwell_solver/test_cavity_mesh.py  
Run: git commit -m "feat: add verifiable PEC cavity model"

### Task 13: DOLFINx/SLEPc H(curl) Cavity Eigensolver

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/dolfinx_3d.py
- Create: tests/maxwell_solver/test_dolfinx_3d.py

**Interfaces:**
- Produces: solve_case(case: MaxwellCase, mesh_level: str, communicator) -> CavityResult.
- CavityResult includes eigenfrequency_hz, analytic_frequency_hz, relative_error, eigenvalue, residual, dof_count, field_energy, phase_reference, mesh metadata, and distributed field.

- [ ] **Step 1: Write coarse smoke and residual tests**

~~~python
def test_cavity_coarse_mode_is_finite(cavity_case):
    result = solve_case(cavity_case, "coarse", MPI.COMM_SELF)
    assert np.isfinite(result.eigenfrequency_hz)
    assert result.field_energy > 0.0
    assert result.residual < 1e-8
    assert result.dof_count <= 250_000

def test_target_is_nearest_te101(cavity_case):
    result = solve_case(cavity_case, "medium", MPI.COMM_SELF)
    assert result.relative_error < 0.05
~~~

- [ ] **Step 2: Verify tests fail**

Run: .environments/maxwell-3d/bin/python -m pytest tests/maxwell_solver/test_dolfinx_3d.py -v  
Expected: FAIL because dolfinx_3d.py is absent.

- [ ] **Step 3: Assemble and solve the complex generalized eigenproblem**

Use first-kind Nedelec H(curl) order 1. Assemble A(u,v)=integral curl(u) dot curl(conj(v)) dx and B(u,v)=integral u dot conj(v) dx, apply zero tangential electric-field degrees of freedom on all PEC facets, configure SLEPc EPS as generalized Hermitian with shift-and-invert targeted at (2*pi*f_TE101/c)^2, request a small cluster, reject null/gradient modes, select the closest physical eigenfrequency, normalize by B-energy, phase-fix against the largest deterministic degree of freedom, and compute the distributed algebraic residual. At coarse and medium levels, require high normalized distributed mass overlap with the analytic TE101 field E=(0, sin(pi*x/Lx)*sin(pi*z/Lz), 0), so scalar frequency agreement cannot hide mode switching or mixing.

- [ ] **Step 4: Run serial coarse/medium tests**

Run: .environments/maxwell-3d/bin/python -m pytest tests/maxwell_solver/test_dolfinx_3d.py -v  
Expected: PASS with no system exceeding 250,000 degrees of freedom.

- [ ] **Step 5: Commit**

Run: git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/dolfinx_3d.py tests/maxwell_solver/test_dolfinx_3d.py  
Run: git commit -m "feat: solve complex PEC cavity eigenmodes"

### Task 14: 3D Convergence, MPI Equivalence, and Field Export

**Files:**
- Create: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/visualization/fields_3d.py
- Create: tests/maxwell_solver/test_cavity_acceptance.py
- Create: tests/maxwell_solver/test_visualization_3d.py
- Create: docs/reports/3d-pec-cavity.md

**Interfaces:**
- Produces: converge_cavity(case) -> CavityConvergence, export_3d(result, output_dir) -> tuple[ArtifactRecord, ...].
- Required artifacts: geometry.png, mesh.png, electric_field.png, phase.png, field_vectors.png, field_isosurface.png, convergence.png, fields.xdmf plus companion data.

- [ ] **Step 1: Write convergence and export inventory tests**

~~~python
def test_cavity_acceptance(converged_cavity):
    assert converged_cavity.fine.relative_error < 0.02
    assert converged_cavity.fine.relative_error < converged_cavity.coarse.relative_error
    assert converged_cavity.fine.residual < 1e-8
    assert converged_cavity.serial_mpi_relative_difference < 1e-8

def test_3d_export_inventory(cavity_result, tmp_path):
    names = {record.path.name for record in export_3d(cavity_result, tmp_path)}
    assert {"geometry.png", "mesh.png", "electric_field.png", "phase.png",
            "field_vectors.png", "field_isosurface.png", "convergence.png",
            "fields.xdmf"} <= names
~~~

- [ ] **Step 2: Verify focused failures**

Run: .environments/maxwell-3d/bin/python -m pytest tests/maxwell_solver/test_cavity_acceptance.py tests/maxwell_solver/test_visualization_3d.py -v  
Expected: FAIL because convergence and export are absent.

- [ ] **Step 3: Implement discontinuous visualization conversion**

Interpolate Nedelec fields into a discontinuous vector Lagrange space suitable for cell-wise output. Export signed real and imaginary components, magnitude, and phase; create orthogonal x/y/z slices, downsampled arrows, one isosurface, mesh/geometry views, and convergence plots. Never treat edge degrees of freedom as nodal vectors.

- [ ] **Step 4: Run convergence in serial and MPI**

Run: bin/notes7-maxwell converge cases/3d_pec_cavity_te101.json  
Expected: coarse, medium, and fine results plus all analytic/residual/error gates.

Run: .environments/maxwell-3d/bin/mpiexec -n 2 .environments/maxwell-3d/bin/python -m experiments.maxwell_solver.backends.dolfinx_3d --case cases/3d_pec_cavity_te101.json --mesh-level fine --json-output /tmp/cavity-mpi.json  
Expected: rank-zero result and relative difference from serial below 1e-8.

Run: .environments/maxwell-3d/bin/python -m pytest tests/maxwell_solver/test_cavity_acceptance.py tests/maxwell_solver/test_visualization_3d.py -v  
Expected: PASS.

- [ ] **Step 5: Record evidence and commit**

docs/reports/3d-pec-cavity.md records equations, dimensions, analytic frequency, meshes, degrees of freedom, eigensolver settings, convergence, residuals, MPI comparison, artifacts, and the explicit smoke-test/non-research limitations.

Run: git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/visualization/fields_3d.py tests/maxwell_solver docs/reports/3d-pec-cavity.md assets/experiments/wsl_validation  
Run: git commit -m "test: verify three-dimensional Maxwell cavity"

### Task 15: Full CLI Workflow, Environment Verification, and Documentation

**Files:**
- Modify: notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/cli.py
- Create: tests/maxwell_solver/test_end_to_end.py
- Create: README.md
- Create: docs/adding-a-backend.md
- Create: docs/reports/environment-audit.md
- Create: docs/reports/release-verification.md
- Create: LICENSE

**Interfaces:**
- Completes: notes7-maxwell check, solve, converge, plot, verify-environment, and list-backends.
- Documents the Backend protocol: name, analysis_types, validate(case), solve(case, staging_dir), versions(), and capabilities().

- [ ] **Step 1: Write end-to-end CLI tests**

~~~python
def test_analytic_end_to_end(project, tmp_path):
    completed = subprocess.run(
        [project / "bin/notes7-maxwell", "solve",
         project / "cases/1a_circular_analytic.json", "--output", tmp_path],
        text=True, capture_output=True,
    )
    assert completed.returncode == 0
    result = json.loads(next(tmp_path.rglob("result.json")).read_text())
    assert result["status"] == "accepted"
    assert result["backend"]["name"] == "scipy-analytic"

def test_failed_gate_is_not_published(project, weak_case, tmp_path):
    completed = run_cli("solve", weak_case, "--output", tmp_path)
    assert completed.returncode != 0
    assert not list(tmp_path.rglob("accepted"))
~~~

- [ ] **Step 2: Run full tests before final wiring**

Run: .environments/maxwell-2d/bin/python -m pytest tests/maxwell_solver -v -m "not requires_3d"  
Run: .environments/maxwell-3d/bin/python -m pytest tests/maxwell_solver -v -m requires_3d  
Expected: end-to-end tests fail only where CLI wiring or documentation assertions remain.

- [ ] **Step 3: Complete CLI orchestration and user documentation**

solve validates, fingerprints, stages, dispatches, translates results, evaluates gates, renders, writes input/result/validation/environment/manifest/log files, and publishes only accepted results. converge runs declared levels and comparisons. plot validates an existing result and regenerates only plots in a new staging directory. verify-environment runs the correct verifier by explicit environment. README documents bootstrap, six commands, example cases, artifact locations, status meanings, limitations, and GitHub setup without credentials.

- [ ] **Step 4: Run final verification**

Run: git diff --check  
Run: .environments/maxwell-2d/bin/python -m pytest -q  
Run: .environments/maxwell-3d/bin/python -m pytest -q -m requires_3d  
Run: bin/notes7-maxwell verify-environment  
Run: bin/notes7-maxwell check cases/2a_uniform_pair.json  
Run: bin/notes7-maxwell check cases/3d_pec_cavity_te101.json  
Run: git status --short  
Expected: all tests and checks pass; only intentional reports/results are tracked; no path under /mnt/d has changed from the source manifest.

- [ ] **Step 5: Commit the release-ready tree**

Run: git add README.md LICENSE docs notes tests scripts environments cases pyproject.toml bin assets/experiments/wsl_validation manifests tools .gitignore  
Run: git commit -m "docs: complete Maxwell solver release verification"

## GitHub Publication Handoff

After Task 15 passes, inspect the final branch and history with git status --short --branch and git log --oneline --decorate. Do not create a remote repository or push until the user supplies or approves the GitHub repository name and visibility. Prepare:

- Suggested repository name: notes7-maxwell
- Suggested branch: main
- Suggested release tag: v0.1.0
- Suggested remote description: Reproducible analytic, FEMWELL 2D, and DOLFINx 3D Maxwell mode solver for Notes 7
- A draft pull request/release summary sourced from docs/reports/release-verification.md
