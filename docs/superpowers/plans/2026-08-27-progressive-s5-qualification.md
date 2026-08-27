# Progressive S5 Formal Numerical Qualification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build, execute, and verify a resumable S5 campaign that formally qualifies the central symmetric taper and central varying-gap coupler using immutable S2-S4 evidence, four planned solves, at most two deterministic third-grid checks, and the frozen qualification gates.

**Architecture:** Add one stage-local runner that imports the frozen S2/S3 builders and analysis functions without modifying the stable Maxwell solver. The runner performs a zero-solver preflight, atomically freezes its selection and reuse ledger, executes durable claimed tasks, assembles two-grid band-1 S matrices, evaluates narrow qualification labels, and generates hash-traceable tables, plots, and a report. One focused test module drives the runner through pure selection, scheduling, gate, artifact, preflight, and resume interfaces before the permanent campaign is allowed to run.

**Tech Stack:** Python 3.11, Meep through `/home/guoba/projects/summer-research/.environments/maxwell-device`, NumPy, Matplotlib, Pydantic-backed device records, pytest, JSON/CSV/NPZ/PNG artifacts.

**Spec:** `docs/superpowers/specs/2026-08-27-progressive-s5-qualification-design.md`

## Global Constraints

- Permanent output is `/home/guoba/projects/summer-research/maxwell-results/progressive-s5-qualification/`.
- Freeze `qualification-selection.json` before the first solver invocation; never revise selection, targets, gates, task identities, or ranking after observing results.
- Select only unchanged central `s2-symmetric-taper` and unchanged central `s3-varying-gap-coupler`; omit `s3-1x2`.
- Plan exactly four initial solves: taper `out` at R22 and coupler `b_in`, `a_out`, `b_out` at R18.
- Permit at most two deterministic coupler R14 third-grid checks and at most two identical retries for solver failures.
- Never exceed the authoritative 24-invocation S5 hard limit; unused budget cannot add cases.
- Reuse only exact hash-verified S2/S3/S4 artifacts and stable source commit `ae5606ad4bdc2be508ae649107e0a501627cafa8`.
- Preserve the distinction among intended-input qualification, converged physical-port band-1 S matrix, all-column numerical qualification, and full scattering-operator unitarity.
- Do not add a post-hoc 92.8:7.2 coupler function target.
- Do not modify or stage unrelated dirty-worktree files.

## File Structure

- Create `scripts/run_progressive_s5_qualification.py`: selection, reuse verification, task construction, durable claims, solving, qualification analysis, plotting, reporting, and CLI orchestration.
- Create `tests/maxwell_device/test_progressive_s5_campaign.py`: all S5 unit, contract, preflight, resume, and artifact tests.
- Preserve `scripts/run_progressive_s2_single_waveguide.py`, `scripts/run_progressive_s3_two_waveguide.py`, and `scripts/run_progressive_s4_parameter_laws.py` as read-only stage dependencies.
- Write permanent runtime results outside the worktree; never commit solver bundles.

---

### Task 1: Frozen selection and immutable reuse ledger

**Files:**
- Create: `tests/maxwell_device/test_progressive_s5_campaign.py`
- Create: `scripts/run_progressive_s5_qualification.py`

**Interfaces:**
- Consumes: S2 `summary.json` and `campaign-manifest.json`; S3 `summary.json`, `campaign-manifest.json`, and `screening-s-matrices.json`; S4 `summary.json`, `campaign-manifest.json`, and `stage-entry-selection.json`.
- Produces: `read_json(path: Path) -> Any`, `write_json(path: Path, value: object) -> None`, `sha256_file(path: Path) -> str`, `build_qualification_selection() -> dict[str, Any]`, `verify_reuse_ledger(selection: Mapping[str, Any]) -> dict[str, Any]`, and `freeze_selection(path: Path, selection: Mapping[str, Any]) -> None`.

- [ ] **Step 1: Write failing selection tests**

```python
def test_selection_freezes_exact_central_candidates_scope_and_budget():
    s5 = _module()
    selection = s5.build_qualification_selection()

    assert selection["candidates"]["s2-single-waveguide"]["case_id"] == "s2-symmetric-taper"
    assert selection["candidates"]["s2-single-waveguide"]["intended_input"] == "in"
    assert selection["candidates"]["s2-single-waveguide"]["function_target"] == "stable-single-channel-transmission"
    assert selection["candidates"]["s3-2x2"]["case_id"] == "s3-varying-gap-coupler"
    assert selection["candidates"]["s3-2x2"]["intended_input"] == "a_in"
    assert selection["candidates"]["s3-2x2"]["function_target"] is None
    assert selection["omitted_families"] == {"s3-1x2": "no eligible object"}
    assert selection["planned_initial_solves"] == 4
    assert selection["maximum_third_grid_checks"] == 2
    assert selection["maximum_identical_retries"] == 2
    assert selection["hard_invocation_limit"] == 24


def test_reuse_ledger_pins_existing_files_and_bundle_hashes():
    s5 = _module()
    selection = s5.build_qualification_selection()
    audit = s5.verify_reuse_ledger(selection)

    assert audit["passed"] is True
    assert audit["stable_source_commit"] == "ae5606ad4bdc2be508ae649107e0a501627cafa8"
    assert audit["s2_taper_grid_resolutions"] == [18, 22]
    assert audit["s3_intended_grid_resolutions"] == [14, 18, 22]
    assert audit["s3_screening_columns"] == ["b_in", "a_out", "b_out"]
    assert all(len(item["sha256"]) == 64 for item in selection["reuse_ledger"])
```

- [ ] **Step 2: Run tests and verify the red state**

Run:

```bash
/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py -k 'selection or reuse_ledger'
```

Expected: FAIL because `run_progressive_s5_qualification.py` and its interfaces do not exist.

- [ ] **Step 3: Implement selection and evidence discovery**

Define constants for the exact upstream result roots, source commit, default output, and budget. Build the ledger by reading upstream rows and selecting:

```python
STUDY_ID = "progressive-s5-qualification"
HARD_INVOCATION_LIMIT = 24
MAXIMUM_THIRD_GRID_CHECKS = 2
MAXIMUM_IDENTICAL_RETRIES = 2
STABLE_SOURCE_COMMIT = "ae5606ad4bdc2be508ae649107e0a501627cafa8"
PORT_ORDER = ["a_in", "b_in", "a_out", "b_out"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def freeze_selection(path: Path, selection: Mapping[str, Any]) -> None:
    normalized = json.loads(json.dumps(selection, sort_keys=True, allow_nan=False))
    if path.exists():
        if read_json(path) != normalized:
            raise RuntimeError("qualification selection is immutable")
        return
    write_json(path, normalized)
```

Each reuse-ledger entry contains `stage`, `role`, `case_id`, `condition`, `resolution`, absolute `path`, bundle or file `sha256`, and expected fingerprint where applicable. Verify bundle `manifest.json` hashes before reporting `passed=True`.

- [ ] **Step 4: Run selection tests and upstream audit**

Run:

```bash
/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py -k 'selection or reuse_ledger'
```

Expected: all selected tests PASS and no solver claim directory is created.

- [ ] **Step 5: Commit only Task 1 files**

```bash
git add scripts/run_progressive_s5_qualification.py tests/maxwell_device/test_progressive_s5_campaign.py
git commit -m "feat: freeze S5 qualification selection"
```

### Task 2: Exact task schedule, durable budget, and resume behavior

**Files:**
- Modify: `scripts/run_progressive_s5_qualification.py`
- Modify: `tests/maxwell_device/test_progressive_s5_campaign.py`

**Interfaces:**
- Consumes: `build_qualification_selection()` and the S2/S3 stage-local record builders.
- Produces: `QualificationTask`, `build_initial_tasks(selection: Mapping[str, Any]) -> list[QualificationTask]`, `rank_third_grid_tasks(column_decisions: Mapping[str, Mapping[str, Any]], selection: Mapping[str, Any]) -> list[QualificationTask]`, `claim_invocation(output: Path, manifest_path: Path, task: QualificationTask, *, hard_limit: int) -> int`, `complete_invocation_claim(output: Path, task: QualificationTask, row: Mapping[str, Any]) -> None`, `reconcile_claim_rows(output: Path, rows: list[dict[str, Any]]) -> list[dict[str, Any]]`, and `build_retry_tasks(rows: list[Mapping[str, Any]], selection: Mapping[str, Any]) -> list[QualificationTask]`.

- [ ] **Step 1: Write failing schedule and budget tests**

```python
def test_initial_schedule_is_exact_four_solve_contract():
    s5 = _module()
    tasks = s5.build_initial_tasks(s5.build_qualification_selection())
    assert [(t.family_id, t.active_input, t.resolution) for t in tasks] == [
        ("s2-single-waveguide", "out", 22),
        ("s3-2x2", "b_in", 18),
        ("s3-2x2", "a_out", 18),
        ("s3-2x2", "b_out", 18),
    ]
    assert all(t.record["geometry"] == tasks[1].record["geometry"] for t in tasks[1:])


def test_third_grid_ranking_is_bounded_and_tie_breaks_by_port_order():
    s5 = _module()
    decisions = {
        "b_in": {"converged": True, "reciprocity_score": 0.004},
        "a_out": {"converged": True, "reciprocity_score": 0.009},
        "b_out": {"converged": True, "reciprocity_score": 0.009},
    }
    tasks = s5.rank_third_grid_tasks(decisions, s5.build_qualification_selection())
    assert [(t.active_input, t.resolution) for t in tasks] == [("a_out", 14), ("b_out", 14)]


def test_claims_enforce_24_run_limit_and_reconcile_interruption(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 23})
    assert s5.claim_invocation(tmp_path, manifest, task, hard_limit=24) == 24
    rows = s5.reconcile_claim_rows(tmp_path, [])
    assert rows[0]["status"] == "failed"
    with pytest.raises(RuntimeError, match="hard invocation limit"):
        s5.claim_invocation(tmp_path, manifest, task._replace(condition="retry-1"), hard_limit=24)
```

- [ ] **Step 2: Run tests and verify failures name missing scheduling interfaces**

Run:

```bash
/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py -k 'schedule or third_grid or claims'
```

Expected: FAIL on undefined `QualificationTask`, task builders, or claim functions.

- [ ] **Step 3: Implement deterministic tasks and durable claims**

Use a named tuple whose identity includes the active input and record:

```python
class QualificationTask(NamedTuple):
    family_id: str
    case_id: str
    condition: str
    active_input: str
    resolution: int
    record: dict[str, Any]
    purpose: str
```

Hash `[family_id, case_id, condition, active_input, resolution, record]` for claim filenames. Create claims with state `started` before solving, then atomically change to `completed` with the normalized result row. Count an interrupted `started` claim as a failed invocation during reconciliation. Generate at most two retries and only for rows whose failure class is `solver-invocation-failure`; never retry `grid-sensitive`, `rejected-physics`, `measurement-invalid`, or `blocked-upstream-evidence`.

- [ ] **Step 4: Run schedule and budget tests**

Run:

```bash
/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py -k 'schedule or third_grid or claims'
```

Expected: all selected tests PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add scripts/run_progressive_s5_qualification.py tests/maxwell_device/test_progressive_s5_campaign.py
git commit -m "feat: enforce S5 qualification budget"
```

### Task 3: Column convergence, reciprocity, and qualification labels

**Files:**
- Modify: `scripts/run_progressive_s5_qualification.py`
- Modify: `tests/maxwell_device/test_progressive_s5_campaign.py`

**Interfaces:**
- Consumes: normalized reused/new result rows, S3 `assemble_screening_s_matrix`, S3 common convergence gates, and frozen candidate targets.
- Produces: `evaluate_s_column(low: Mapping[str, Any], high: Mapping[str, Any]) -> dict[str, Any]`, `assemble_grid_s_matrix(rows: list[Mapping[str, Any]], resolution: int) -> dict[str, Any]`, `reciprocity_contributions(matrix_record: Mapping[str, Any]) -> dict[str, float]`, `evaluate_reverse_taper(forward: Mapping[str, Any], reverse: Mapping[str, Any]) -> dict[str, Any]`, and `evaluate_qualification(*, taper_ofat_passed: bool, taper_reverse_passed: bool, coupler_ofat_passed: bool, coupler_columns_converged: bool, matrix_diagnostics_passed: bool) -> dict[str, Any]`.

- [ ] **Step 1: Write failing gate tests**

```python
def _column_row(*, transmission: float, phase: float, overlap: float):
    return {
        "total_transmission": transmission,
        "reflectance": 0.001,
        "mode_purity": 0.99,
        "power_balance_residual": 0.009,
        "insertion_loss_db": 0.03,
        "corrected_phase_rad": phase,
        "split_fractions": {"a_out": 0.8, "b_out": 0.2},
        "normalized_imbalance": 0.6,
        "field_overlap": overlap,
        "channel_signature": "bands-1-4",
    }


def test_two_grid_columns_gate_every_declared_metric():
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=1.0)
    high = _column_row(transmission=0.995, phase=0.12, overlap=0.995)
    accepted = s5.evaluate_s_column(low, high)
    assert accepted["status"] == "accepted"
    assert accepted["converged"] is True

    bad = _column_row(transmission=0.950, phase=0.30, overlap=0.95)
    rejected = s5.evaluate_s_column(low, bad)
    assert rejected["status"] == "grid-sensitive"
    assert "transmission drift exceeds 0.02" in rejected["failure_reasons"]
    assert "corrected phase drift exceeds 0.05 rad" in rejected["failure_reasons"]
    assert "field overlap below 0.98" in rejected["failure_reasons"]


def test_labels_never_upgrade_coupler_to_function_or_all_column_qualification():
    s5 = _module()
    decision = s5.evaluate_qualification(
        taper_ofat_passed=True,
        taper_reverse_passed=True,
        coupler_ofat_passed=True,
        coupler_columns_converged=True,
        matrix_diagnostics_passed=True,
    )
    assert decision["s2-single-waveguide"]["function_qualified"] is True
    assert decision["s3-2x2"]["function_qualified"] is False
    assert decision["s3-2x2"]["intended_input_status"] == "numerically-qualified"
    assert decision["s3-2x2"]["matrix_status"] == "converged-physical-port-band-1-s-matrix"
    assert decision["s3-2x2"]["all_column_numerically_qualified"] is False
    assert decision["s3-2x2"]["full_scattering_operator_unitary"] is False


def test_any_ofat_failure_stops_candidate_upgrade():
    s5 = _module()
    decision = s5.evaluate_qualification(
        taper_ofat_passed=False,
        taper_reverse_passed=True,
        coupler_ofat_passed=False,
        coupler_columns_converged=True,
        matrix_diagnostics_passed=True,
    )
    assert decision["s2-single-waveguide"]["status"] == "ofat-failed"
    assert decision["s2-single-waveguide"]["function_qualified"] is False
    assert decision["s3-2x2"]["intended_input_status"] == "ofat-failed"
```

- [ ] **Step 2: Run gate tests and verify the red state**

Run:

```bash
/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py -k 'column or labels or ofat or reverse'
```

Expected: FAIL on missing analysis functions.

- [ ] **Step 3: Implement the narrow qualification evaluator**

Use the frozen thresholds:

```python
GRID_LIMITS = {
    "total_transmission": 0.02,
    "reflectance": 0.02,
    "mode_purity": 0.02,
    "power_balance_residual": 0.02,
    "insertion_loss_db": 0.05,
    "corrected_phase_rad": 0.05,
    "split_fraction": 0.02,
    "normalized_imbalance": 0.02,
}
PHYSICAL_LIMITS = {
    "power_balance_residual_max": 0.02,
    "mode_purity_min": 0.95,
    "field_decay_ratio_max": 0.001,
    "maximum_singular_value": 1.02,
    "power_reciprocity_difference": 0.02,
    "complex_reciprocity_difference": 0.02,
}
```

Reuse S3's shared-gauge S assembly, but create a matrix record for each resolution. Normalize phase differences with wrapping to `[-pi, pi]`. Require identical channel signatures and `field_overlap >= 0.98`. Calculate each complementary column's reciprocity score as the maximum of its power and common-gauge complex reciprocal-pair errors. Compare reverse taper observables using mapped ports and reciprocal propagation; store internal-field overlap only as a diagnostic.

- [ ] **Step 4: Run gate tests plus S3 regression tests**

Run:

```bash
env MPLCONFIGDIR=/tmp/maxwell-s5-gate-mpl /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py tests/maxwell_device/test_progressive_s3_campaign.py
```

Expected: PASS with zero failures.

- [ ] **Step 5: Commit Task 3**

```bash
git add scripts/run_progressive_s5_qualification.py tests/maxwell_device/test_progressive_s5_campaign.py
git commit -m "feat: evaluate S5 qualification gates"
```

### Task 4: Zero-solver preflight and safe CLI orchestration

**Files:**
- Modify: `scripts/run_progressive_s5_qualification.py`
- Modify: `tests/maxwell_device/test_progressive_s5_campaign.py`

**Interfaces:**
- Consumes: selection, evidence audit, task builders, durable claims, S2/S3 solver adapters, and qualification analysis.
- Produces: `preflight_campaign(output: Path) -> dict[str, Any]`, `execute_tasks(output: Path, manifest_path: Path, tasks: list[QualificationTask], solve_task: Callable[[QualificationTask], dict[str, Any]]) -> list[dict[str, Any]]`, `main(argv: list[str] | None = None) -> int`, and CLI flags `--output` and `--preflight-only`.

- [ ] **Step 1: Write failing preflight and resume tests**

```python
def test_preflight_freezes_selection_and_four_inputs_without_claims(tmp_path):
    s5 = _module()
    output = tmp_path / "s5"
    assert s5.main(["--output", str(output), "--preflight-only"]) == 0
    manifest = json.loads((output / "campaign-manifest.json").read_text())
    frozen = json.loads((output / "qualification-selection.json").read_text())
    assert manifest["status"] == "preflight_passed"
    assert manifest["solver_invocations"] == 0
    assert manifest["planned_initial_solves"] == 4
    assert frozen == s5.build_qualification_selection()
    assert len(list((output / "inputs" / "initial").glob("*.json"))) == 4
    assert not (output / "invocation-claims").exists()


def test_preflight_refuses_changed_frozen_selection(tmp_path):
    s5 = _module()
    output = tmp_path / "s5"
    assert s5.main(["--output", str(output), "--preflight-only"]) == 0
    path = output / "qualification-selection.json"
    changed = json.loads(path.read_text())
    changed["hard_invocation_limit"] = 25
    path.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(RuntimeError, match="immutable"):
        s5.main(["--output", str(output), "--preflight-only"])
```

- [ ] **Step 2: Run CLI tests and verify they fail**

Run:

```bash
/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py -k 'preflight or resume'
```

Expected: FAIL because CLI orchestration is not implemented.

- [ ] **Step 3: Implement preflight and campaign state transitions**

Preflight sequence:

1. require the selected output to be absent or an exact resumable S5 root;
2. load upstream summaries and build the selection in memory;
3. verify stable source, geometry identity, port directions, hashes, manifests, and reused result statuses;
4. atomically freeze selection;
5. write four normalized input records under `inputs/initial/`;
6. write a manifest with `status=preflight_passed`, zero invocations, planned count four, limits, evidence audit, and selection hash;
7. assert no claim path exists in preflight-only mode.

Full run sequence reconciles claims, executes missing initial tasks, handles at most two eligible identical retries, evaluates R18/R22 columns, creates permitted R14 tasks, executes them, then analyzes and publishes. Update terminal manifest status only after plotting and inventory validation complete.

- [ ] **Step 4: Run all S5 tests and a real temporary preflight**

Run:

```bash
env MPLCONFIGDIR=/tmp/maxwell-s5-preflight-mpl /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py
```

Run:

```bash
S5_TMP=$(mktemp -d /tmp/maxwell-s5-preflight.XXXXXX)
env MPLCONFIGDIR=/tmp/maxwell-s5-preflight-mpl /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python scripts/run_progressive_s5_qualification.py --output "$S5_TMP/result" --preflight-only
jq '{status,solver_invocations,planned_initial_solves,hard_invocation_limit}' "$S5_TMP/result/campaign-manifest.json"
```

Expected: tests PASS; CLI exits zero; manifest shows `preflight_passed`, `0`, `4`, and `24`; no invocation claim exists.

- [ ] **Step 5: Commit Task 4**

```bash
git add scripts/run_progressive_s5_qualification.py tests/maxwell_device/test_progressive_s5_campaign.py
git commit -m "feat: orchestrate resumable S5 campaign"
```

### Task 5: Qualification tables, plots, inventory, and report

**Files:**
- Modify: `scripts/run_progressive_s5_qualification.py`
- Modify: `tests/maxwell_device/test_progressive_s5_campaign.py`

**Interfaces:**
- Consumes: normalized rows, per-column decisions, R18/R22 matrices, reverse decision, OFAT audit, and final candidate decisions.
- Produces: `write_campaign_artifacts(output: Path, *, selection: Mapping[str, Any], rows: list[Mapping[str, Any]], column_decisions: Mapping[str, Mapping[str, Any]], matrix_records: Mapping[int, Mapping[str, Any]], candidate_decisions: Mapping[str, Mapping[str, Any]], invocation_count: int) -> list[dict[str, Any]]`, `write_qualification_plots(output: Path, *, rows: list[Mapping[str, Any]], column_decisions: Mapping[str, Mapping[str, Any]], matrix_records: Mapping[int, Mapping[str, Any]]) -> list[dict[str, Any]]`, `verify_plot_inventory(inventory: list[Mapping[str, Any]]) -> None`, and required JSON/CSV/PNG/Markdown outputs.

- [ ] **Step 1: Write failing artifact-contract tests**

```python
def test_artifacts_disclose_gates_scope_and_plot_hashes(tmp_path):
    s5 = _module()
    selection = s5.build_qualification_selection()
    decisions = {
        "s2-single-waveguide": {
            "status": "function-qualified",
            "label": "function-qualified stable single-channel transmission",
        },
        "s3-2x2": {
            "status": "numerically-qualified",
            "label": "numerically-qualified intended-input response",
            "matrix_status": "converged-physical-port-band-1-s-matrix",
        },
    }
    rows = [
        {
            "family_id": "s2-single-waveguide",
            "case_id": "s2-symmetric-taper",
            "condition": "reverse-out",
            "active_input": "out",
            "resolution": 22,
            "status": "accepted",
            "total_transmission": 0.99,
            "reflectance": 0.001,
            "mode_purity": 0.99,
            "power_balance_residual": 0.009,
            "insertion_loss_db": 0.04,
            "corrected_phase_rad": 0.01,
        }
    ]
    column_decisions = {
        port: {"status": "accepted", "converged": True, "reciprocity_score": 0.001}
        for port in ("a_in", "b_in", "a_out", "b_out")
    }
    identity_real = [[1.0 if row == column else 0.0 for column in range(4)] for row in range(4)]
    zeros = [[0.0 for column in range(4)] for row in range(4)]
    matrix_records = {
        resolution: {
            "resolution": resolution,
            "port_order": ["a_in", "b_in", "a_out", "b_out"],
            "matrix_real": identity_real,
            "matrix_imag": zeros,
            "matrix_magnitude": identity_real,
            "matrix_phase_rad": zeros,
            "diagnostics": {
                "maximum_singular_value": 1.0,
                "maximum_power_reciprocity_difference": 0.0,
                "maximum_complex_reciprocity_difference": 0.0,
                "passed": True,
            },
        }
        for resolution in (18, 22)
    }
    inventory = s5.write_campaign_artifacts(
        tmp_path,
        selection=selection,
        rows=rows,
        column_decisions=column_decisions,
        matrix_records=matrix_records,
        candidate_decisions=decisions,
        invocation_count=4,
    )
    required = {
        "qualification-summary.json",
        "qualification-gates.csv",
        "s-matrix-columns.csv",
        "research-report.md",
        "plot-inventory.json",
    }
    assert required <= {path.name for path in tmp_path.iterdir()}
    assert inventory
    assert all(len(item["sha256"]) == 64 for item in inventory)
    report = (tmp_path / "research-report.md").read_text()
    assert "function-qualified stable single-channel transmission" in report
    assert "numerically-qualified intended-input response" in report
    assert "not an all-column numerically-qualified S matrix" in report
    assert "not full scattering-operator unitarity" in report


def test_plot_inventory_rejects_missing_or_changed_png(tmp_path):
    s5 = _module()
    png = tmp_path / "plots" / "gate-utilization.png"
    png.parent.mkdir()
    png.write_bytes(b"png")
    inventory = [{"path": str(png), "sha256": s5.sha256_file(png)}]
    s5.verify_plot_inventory(inventory)
    png.write_bytes(b"changed")
    with pytest.raises(RuntimeError, match="plot inventory hash mismatch"):
        s5.verify_plot_inventory(inventory)
```

- [ ] **Step 2: Run artifact tests and verify the red state**

Run:

```bash
env MPLCONFIGDIR=/tmp/maxwell-s5-artifact-mpl /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py -k 'artifact or plot or report'
```

Expected: FAIL on undefined artifact functions or missing outputs.

- [ ] **Step 3: Implement deterministic publication**

Create:

- `qualification-summary.json` with candidate labels, omitted families, gates, matrix scopes, task counts, and upstream hashes;
- `qualification-gates.csv` with candidate, gate, observed value/change, threshold, units, source reference, and pass/fail;
- `s-matrix-columns.csv` with active input, resolution, convergence evidence, and every band-1 complex coefficient;
- `s-matrices-R18.json` and `s-matrices-R22.json` with port order and scope;
- gate-utilization, OFAT-change, candidate-field-comparison, S magnitude/phase, passivity, and reciprocity plots;
- `plot-inventory.json` with relative path, semantic description, units, source bundle paths/fingerprints, and SHA-256;
- `research-report.md` with explicit qualification and non-qualification statements.

Use atomic JSON/CSV/report writes. Generate plots only from verified stored fields/results. Never infer missing units or create a placeholder image; record an unavailable reason instead.

- [ ] **Step 4: Run S5 artifact tests and visualization regression tests**

Run:

```bash
env MPLCONFIGDIR=/tmp/maxwell-s5-artifact-mpl /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_progressive_s5_campaign.py tests/maxwell_solver/test_visualization_2d.py
```

Expected: PASS with zero failures.

- [ ] **Step 5: Commit Task 5**

```bash
git add scripts/run_progressive_s5_qualification.py tests/maxwell_device/test_progressive_s5_campaign.py
git commit -m "feat: publish S5 qualification evidence"
```

### Task 6: Permanent campaign execution and terminal verification

**Files:**
- Verify: `scripts/run_progressive_s5_qualification.py`
- Verify: `tests/maxwell_device/test_progressive_s5_campaign.py`
- Create outside git: `/home/guoba/projects/summer-research/maxwell-results/progressive-s5-qualification/`

**Interfaces:**
- Consumes: the completed runner and immutable upstream evidence.
- Produces: the permanent S5 result tree and a terminal, evidence-backed research conclusion.

- [ ] **Step 1: Run the fresh scoped verification suite**

```bash
env MPLCONFIGDIR=/tmp/maxwell-s5-final-test-mpl /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q \
  tests/maxwell_device/test_progressive_s5_campaign.py \
  tests/maxwell_device/test_progressive_s4_campaign.py \
  tests/maxwell_device/test_progressive_s3_campaign.py \
  tests/maxwell_device/test_progressive_s2_campaign.py \
  tests/maxwell_solver/test_visualization_2d.py
/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m py_compile scripts/run_progressive_s5_qualification.py
```

Expected: all tests PASS and compilation exits zero.

- [ ] **Step 2: Prove the permanent output root is absent**

```bash
test ! -e /home/guoba/projects/summer-research/maxwell-results/progressive-s5-qualification
```

Expected: exit zero. If the root already exists, inspect its manifest and either resume the exact frozen campaign or stop; never overwrite or delete it automatically.

- [ ] **Step 3: Run permanent zero-solver preflight**

```bash
env MPLCONFIGDIR=/tmp/maxwell-s5-mpl /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python \
  scripts/run_progressive_s5_qualification.py --preflight-only
jq '{status,solver_invocations,planned_initial_solves,hard_invocation_limit}' \
  /home/guoba/projects/summer-research/maxwell-results/progressive-s5-qualification/campaign-manifest.json
```

Expected: `preflight_passed`, zero invocations, four planned initial solves, hard limit 24, and a frozen selection file.

- [ ] **Step 4: Execute or safely resume the permanent campaign**

```bash
env MPLCONFIGDIR=/tmp/maxwell-s5-mpl /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python \
  scripts/run_progressive_s5_qualification.py
```

Expected: terminal exit zero. Monitor `campaign-manifest.json` and durable claims; do not launch a duplicate process. The normal non-retry count is four to six and the operational maximum including retries is eight, all below the hard limit 24.

- [ ] **Step 5: Assert terminal manifest, claims, and scientific scope**

```bash
RESULT=/home/guoba/projects/summer-research/maxwell-results/progressive-s5-qualification
jq -e '.status == "completed" and .solver_invocations <= 24' "$RESULT/campaign-manifest.json"
jq -e '.candidates["s2-single-waveguide"].case_id == "s2-symmetric-taper" and .candidates["s3-2x2"].case_id == "s3-varying-gap-coupler" and .candidates["s3-2x2"].function_target == null' "$RESULT/qualification-selection.json"
test "$(find "$RESULT/invocation-claims" -name '*.json' -type f -exec jq -r '.state' {} \; | sort -u)" = "completed"
test -s "$RESULT/qualification-summary.json"
test -s "$RESULT/qualification-gates.csv"
test -s "$RESULT/s-matrix-columns.csv"
test -s "$RESULT/research-report.md"
test -s "$RESULT/plot-inventory.json"
```

Expected: all commands exit zero. Report the actual terminal labels; do not require positive qualification if the evidence instead yields a valid negative result.

- [ ] **Step 6: Visually inspect representative plots and verify inventory hashes**

Inspect gate utilization, taper forward/reverse comparison, coupler field comparison, R18/R22 S magnitude/phase, and reciprocity plots. Run the runner's inventory verifier against `plot-inventory.json`. Confirm titles, axes, units, port order, and scope labels are readable and consistent with the JSON evidence.

- [ ] **Step 7: Run fresh post-campaign verification and hand off**

Repeat the Step 1 test and compile commands after the permanent campaign. Apply `superpowers:verification-before-completion`, then report selected candidates, actual invocation count, taper label, coupler intended-input label, matrix label, failed/unavailable gates, limitations, and clickable paths to the report, selection, summary, tables, plots, runner, tests, and plan.
