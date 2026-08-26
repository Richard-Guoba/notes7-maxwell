# S1 Historical Provenance Recovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restore the existing S1 campaign's zero-solver analysis path by authenticating recorded repository sources from Git objects while keeping every campaign-mutating command locked to its frozen runtime.

**Architecture:** Repository-backed `SourceRef` records are authenticated from the blob at their recorded commit; results-root records remain filesystem-authenticated. A centralized current-runtime gate protects campaign control and execution commands, while analysis and report manifests validate their own recorded runtime inventories historically and verification executes only under the report runtime.

**Tech Stack:** Python 3.12, `subprocess` Git plumbing, `pathlib`, SHA-256, pytest, immutable canonical JSON campaign artifacts

**Spec:** `docs/superpowers/specs/2026-08-25-s1-historical-provenance-recovery-design.md`

## Global Constraints

- Read the spec and this complete plan before editing code.
- Do not change the campaign, analysis, report, `SourceRef`, or content-ID schemas.
- Do not add a fourth runtime source file or change `RUNTIME_FILES`; the active campaign freezes the existing three-file inventory.
- Do not change the campaign ID, budget, invocation plan, authority rules, numerical qualification gates, or early-terminal rules.
- Do not retry the interrupted anchor or create a fifth claim.
- Do not edit, replace, copy, or rehash any pre-existing active-campaign artifact.
- Do not add a provenance override, compatibility switch, or waiver.
- All implementation steps are test-driven: observe the intended failure before production edits, then make the smallest change that passes.
- Unit and integration tests must use fake producers or spawn sentinels; no test may invoke the eigensolver.
- Run all commands from `/home/guoba/projects/summer-research/.worktrees/progressive-s1` with `.environments/maxwell-2d/bin/python`.
- Preserve unrelated user changes. Stop if the worktree is not clean at the task boundary.

## File structure

- Modify `scripts/progressive_s1_analysis.py`: own safe repository Git-object lookup plus repository/results `SourceRef` creation and validation semantics.
- Modify `scripts/run_progressive_s1_cross_sections.py`: own runtime-inventory validation, live command gates, and derived-artifact execution identity rules.
- Create `tests/maxwell_modes/test_progressive_s1_provenance.py`: focused Git-object and adversarial `SourceRef` tests that need no campaign fixture.
- Modify `tests/maxwell_modes/test_progressive_s1_campaign.py`: reuse the established campaign fixtures for command-boundary and zero-solver derived-artifact integration tests.
- Do not create another production module: doing so would either escape or change the active campaign's frozen runtime identity.

---

### Task 1: Authenticate repository SourceRefs from recorded Git blobs

**Files:**
- Create: `tests/maxwell_modes/test_progressive_s1_provenance.py`
- Modify: `scripts/progressive_s1_analysis.py:1-20,320-398`

**Interfaces:**
- Consumes: existing `_checked_base(Path)`, `_checked_relative_path(str)`, `_reject_symlink_components(Path, PurePosixPath)`, `_validate_size_hash(Mapping, bytes)`, `SOURCE_ROLES`, and `_COMMIT_RE`.
- Produces: `_repository_blob_at_commit(base: Path, commit: str, relative: PurePosixPath) -> bytes`; unchanged `source_ref(...) -> dict[str, object]`; revised `validate_source_ref(...) -> Path | None`, returning a checked `Path` only for `results-root` and `None` after successful historical repository authentication.

- [ ] **Step 1: Add temporary-Git-repository test helpers**

Create `tests/maxwell_modes/test_progressive_s1_provenance.py` with imports and these exact helpers:

```python
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess

import pytest


def _git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _repository(tmp_path: Path) -> tuple[Path, str, str]:
    root = tmp_path / "repository"
    root.mkdir(parents=True)
    _git(root, "init")
    _git(root, "config", "user.name", "S1 provenance test")
    _git(root, "config", "user.email", "s1-provenance@example.invalid")
    source = root / "runtime.py"
    source.write_text("version = 'A'\n", encoding="utf-8")
    _git(root, "add", "runtime.py")
    _git(root, "commit", "-m", "runtime A")
    commit_a = _git(root, "rev-parse", "HEAD")
    source.write_text("version = 'B'\n", encoding="utf-8")
    _git(root, "add", "runtime.py")
    _git(root, "commit", "-m", "runtime B")
    commit_b = _git(root, "rev-parse", "HEAD")
    return root, commit_a, commit_b


def _bases(repository: Path) -> dict[str, Path]:
    return {
        "implementation-worktree": repository,
        "project-root": repository,
        "results-root": repository,
    }
```

- [ ] **Step 2: Write the failing historical-authentication tests**

Append these tests. They require commit A to remain valid while the checkout contains commit B and require dirty bytes to be rejected at creation:

```python
def test_repository_source_ref_authenticates_recorded_blob_after_checkout_advances(
    tmp_path: Path,
) -> None:
    from scripts.progressive_s1_analysis import source_ref, validate_source_ref

    root, commit_a, commit_b = _repository(tmp_path)
    _git(root, "checkout", "--detach", commit_a)
    reference = source_ref("project-root", root, root / "runtime.py", commit_a)
    _git(root, "checkout", "--detach", commit_b)

    assert (root / "runtime.py").read_text(encoding="utf-8") == "version = 'B'\n"
    assert validate_source_ref(reference, _bases(root)) is None


def test_repository_source_ref_creation_rejects_dirty_bytes_for_clean_commit(
    tmp_path: Path,
) -> None:
    from scripts.progressive_s1_analysis import source_ref

    root, _, commit_b = _repository(tmp_path)
    (root / "runtime.py").write_text("version = 'dirty'\n", encoding="utf-8")

    with pytest.raises(ValueError, match="working tree bytes|recorded commit"):
        source_ref("project-root", root, root / "runtime.py", commit_b)
```

- [ ] **Step 3: Write the failing Git tree-entry and digest attack tests**

Append the exact adversarial cases below:

```python
def test_repository_source_ref_rejects_wrong_digest_missing_commit_and_wrong_repository(
    tmp_path: Path,
) -> None:
    from scripts.progressive_s1_analysis import source_ref, validate_source_ref

    root, _, commit_b = _repository(tmp_path / "first")
    other = tmp_path / "second-repository"
    other.mkdir()
    _git(other, "init")
    reference = source_ref("project-root", root, root / "runtime.py", commit_b)

    with pytest.raises(ValueError, match="sha256"):
        validate_source_ref({**reference, "sha256": "0" * 64}, _bases(root))
    with pytest.raises(ValueError, match="bytes"):
        validate_source_ref({**reference, "bytes": reference["bytes"] + 1}, _bases(root))
    with pytest.raises(ValueError, match="Git lookup|commit"):
        validate_source_ref({**reference, "source_commit": "f" * 40}, _bases(root))
    with pytest.raises(ValueError, match="Git lookup|commit"):
        validate_source_ref(reference, _bases(other))


@pytest.mark.parametrize(
    ("path", "mode"),
    [("linked.py", "120000"), ("nested", "040000"), ("vendor", "160000")],
)
def test_repository_source_ref_rejects_non_regular_tree_entries(
    tmp_path: Path, path: str, mode: str
) -> None:
    from scripts.progressive_s1_analysis import validate_source_ref

    root, _, commit_b = _repository(tmp_path)
    if mode == "120000":
        (root / path).symlink_to("runtime.py")
        _git(root, "add", path)
    elif mode == "040000":
        (root / path).mkdir()
        (root / path / "member.txt").write_text("member\n", encoding="utf-8")
        _git(root, "add", f"{path}/member.txt")
    else:
        _git(root, "update-index", "--add", "--cacheinfo", f"160000,{commit_b},{path}")
    _git(root, "commit", "-m", f"add mode {mode}")
    commit = _git(root, "rev-parse", "HEAD")
    reference = {
        "base_role": "project-root",
        "path": path,
        "bytes": 0,
        "sha256": hashlib.sha256(b"").hexdigest(),
        "source_commit": commit,
    }

    with pytest.raises(ValueError, match="ordinary blob|tree entry"):
        validate_source_ref(reference, _bases(root))


def test_repository_source_ref_rejects_missing_and_traversal_paths(tmp_path: Path) -> None:
    from scripts.progressive_s1_analysis import source_ref, validate_source_ref

    root, _, commit_b = _repository(tmp_path)
    reference = source_ref("project-root", root, root / "runtime.py", commit_b)
    with pytest.raises(ValueError, match="tree entry|missing"):
        validate_source_ref({**reference, "path": "missing.py"}, _bases(root))
    with pytest.raises(ValueError, match="relative|parent"):
        validate_source_ref({**reference, "path": "../runtime.py"}, _bases(root))
```

- [ ] **Step 4: Run the focused tests and confirm RED**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_provenance.py -v
```

Expected: failures show that repository validation reads the current checkout, accepts a fabricated commit during creation, or accepts a non-regular Git tree entry. No solver process is started.

- [ ] **Step 5: Implement safe Git-object lookup**

In `scripts/progressive_s1_analysis.py`, import `subprocess` and add `_repository_blob_at_commit` immediately before `source_ref`. Implement this exact contract:

```python
def _git_bytes(base: Path, *arguments: str) -> bytes:
    completed = subprocess.run(
        ["git", "-C", str(base), *arguments],
        check=False,
        capture_output=True,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"repository SourceRef Git lookup failed: {message}")
    return completed.stdout


def _repository_blob_at_commit(
    base: Path, commit: str, relative: PurePosixPath
) -> bytes:
    if _COMMIT_RE.fullmatch(commit) is None:
        raise ValueError("repository SourceRef requires a 40-hex commit")
    top = Path(
        _git_bytes(base, "rev-parse", "--show-toplevel")
        .decode("utf-8", errors="strict")
        .strip()
    ).resolve(strict=True)
    if top != base:
        raise ValueError("repository SourceRef base is not the Git worktree root")
    if _git_bytes(base, "cat-file", "-t", commit) != b"commit\n":
        raise ValueError("repository SourceRef object is not a commit")
    listing = _git_bytes(base, "ls-tree", "-z", commit, "--", relative.as_posix())
    records = [record for record in listing.split(b"\0") if record]
    if len(records) != 1 or b"\t" not in records[0]:
        raise ValueError("repository SourceRef path has no exact tree entry")
    identity, raw_path = records[0].split(b"\t", 1)
    fields = identity.split(b" ")
    if len(fields) != 3 or raw_path != os.fsencode(relative.as_posix()):
        raise ValueError("repository SourceRef path has no exact tree entry")
    mode, kind, object_id = fields
    if mode not in {b"100644", b"100755"} or kind != b"blob" or not re.fullmatch(
        rb"[0-9a-f]{40}|[0-9a-f]{64}", object_id
    ):
        raise ValueError("repository SourceRef tree entry is not an ordinary blob")
    return _git_bytes(base, "cat-file", "blob", object_id.decode("ascii"))
```

Preserve `_checked_base` and `_checked_relative_path` before every Git call. Do not pass a combined `commit:path` expression to Git.

- [ ] **Step 6: Route SourceRef creation and validation by role**

Change `source_ref` so repository roles compare the checked current file bytes with `_repository_blob_at_commit(root, source_commit, relative)` before returning the record. Raise `ValueError("repository SourceRef working tree bytes differ from recorded commit")` on mismatch.

Change `validate_source_ref` to:

```python
def validate_source_ref(record: object, bases: Mapping[str, Path]) -> Path | None:
```

For `results-root`, retain the current fixed-root, absolute-path, symlink, regular-file, size, and digest checks and return the checked path. For repository roles, skip current-file resolution, authenticate `_repository_blob_at_commit(root, commit, relative)`, call `_validate_size_hash(record, blob)`, and return `None`.

In `test_reference_validation_enforces_exact_roles_and_campaign_boundaries`, keep the FileRef assertions unchanged and replace its repository setup/assertions with:

```python
    implementation = tmp_path / "implementation"
    project = tmp_path / "project"
    results = tmp_path / "results"
    for base in (implementation, project, results):
        base.mkdir()
    subprocess.run(["git", "-C", str(project), "init"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(project), "config", "user.name", "S1 reference test"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(project), "config", "user.email", "s1-ref@example.invalid"],
        check=True,
    )
    source = project / "source.txt"
    source.write_text("stable", encoding="utf-8")
    subprocess.run(["git", "-C", str(project), "add", "source.txt"], check=True)
    subprocess.run(
        ["git", "-C", str(project), "commit", "-m", "stable source"], check=True
    )
    commit = subprocess.run(
        ["git", "-C", str(project), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    ref = source_ref("project-root", project, source, commit)
    bases = {
        "implementation-worktree": implementation,
        "project-root": project,
        "results-root": results,
    }
    assert validate_source_ref(ref, bases) is None
    with pytest.raises(ValueError):
        validate_source_ref({**ref, "base_role": "results-root"}, bases)
```

- [ ] **Step 7: Run focused and existing reference tests**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_provenance.py tests/maxwell_modes/test_progressive_s1_campaign.py -k "source_ref or reference_validation" -v
```

Expected: all selected tests pass and no eigensolver appears in captured calls.

- [ ] **Step 8: Commit Task 1**

```bash
git add scripts/progressive_s1_analysis.py tests/maxwell_modes/test_progressive_s1_provenance.py tests/maxwell_modes/test_progressive_s1_campaign.py
git commit -m "fix: authenticate S1 source refs from git objects"
```

---

### Task 2: Gate every campaign mutation by the frozen live runtime

**Files:**
- Modify: `scripts/run_progressive_s1_cross_sections.py:667-742,1791-1870,4877-5290`
- Modify: `tests/maxwell_modes/test_progressive_s1_campaign.py:1-120,3700-3800`

**Interfaces:**
- Consumes: Task 1 `source_ref`, `_git_head`, `_completed`, `_runtime_inventory`, `RUNTIME_FILES`, and validated campaign manifests.
- Produces: `_require_live_runtime(expected_commit: str, expected_inventory: object, label: str) -> None` and `_require_live_campaign_runtime(manifest: Mapping[str, object]) -> None`.

- [ ] **Step 1: Add a clean two-commit runtime checkout fixture**

In `tests/maxwell_modes/test_progressive_s1_campaign.py`, add these constants and helper near the other top-level fixtures:

```python
CAMPAIGN_RUNTIME_COMMIT = "c30b8dc9e560776220dcae15aee65e5f9b783d6c"
DERIVED_RUNTIME_COMMIT = "9f5fa1365756fdaef54b41d8e36ccd7adc5b7920"
REPORT_RUNTIME_COMMIT = "11d173701e513faf5d1a58b8e5db1ac163c9ef0f"


def _git_checkout(root: Path, commit: str) -> None:
    subprocess.run(
        ["git", "-C", str(root), "checkout", "--detach", commit],
        check=True,
        capture_output=True,
        text=True,
    )


def _isolated_runtime_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = tmp_path / "runtime-repository"
    subprocess.run(
        ["git", "clone", "--no-hardlinks", str(PROJECT_ROOT), str(runtime_root)],
        check=True,
        capture_output=True,
        text=True,
    )
    _git_checkout(runtime_root, CAMPAIGN_RUNTIME_COMMIT)
    monkeypatch.setattr(campaign, "IMPLEMENTATION_ROOT", runtime_root)
    monkeypatch.setattr(campaign, "PROJECT_ROOT", runtime_root)
    return runtime_root
```

The clone is local, detached, disposable, and contains both recorded commits. It must not fetch or access the network.

- [ ] **Step 2: Write the failing later-runtime mutation test**

Add this parameterized test after the existing terminal-authority command gate tests:

```python
@pytest.mark.parametrize(
    "command",
    ["authorize", "terminate", "run-next", "retry", "recover"],
)
def test_campaign_mutations_reject_runtime_newer_than_campaign_before_side_effects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    message = tmp_path / "runtime-gate-message.txt"
    message.write_text("This command must stop at the runtime gate.\n", encoding="utf-8")
    before = {
        path.relative_to(campaign_root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in campaign_root.rglob("*")
        if path.is_file()
    }
    _git_checkout(runtime_root, DERIVED_RUNTIME_COMMIT)
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    operations = {
        "authorize": lambda: campaign.authorize_campaign(
            campaign_root, preflight_root, "anchor", message, 4
        ),
        "terminate": lambda: campaign.terminate_campaign(
            campaign_root, preflight_root, message
        ),
        "run-next": lambda: campaign.run_next(
            campaign_root, "anchor", authorization
        ),
        "retry": lambda: campaign.retry_attempt(
            campaign_root, "s1-rectangle-anchor--m1-coarse", authorization
        ),
        "recover": lambda: campaign.recover_attempt(
            campaign_root, "missing-attempt"
        ),
    }

    with pytest.raises(ValueError, match="live campaign runtime"):
        operations[command]()
    after = {
        path.relative_to(campaign_root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in campaign_root.rglob("*")
        if path.is_file()
    }
    assert after == before
    assert never.calls == []
```

- [ ] **Step 3: Write failing preflight and dirty-runtime tests**

Add:

```python
def test_preflight_records_blocked_lineage_under_newer_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    campaign_root = _materialize(tmp_path, monkeypatch)
    _git_checkout(runtime_root, DERIVED_RUNTIME_COMMIT)
    report = _load(_preflight(campaign_root, monkeypatch) / "preflight-report.json")
    assert report["status"] == "blocked"
    head_gate = next(
        gate
        for gate in report["lineage_audit"]["gates"]
        if gate["name"] == "campaign-head"
    )
    assert head_gate["passed"] is False


@pytest.mark.parametrize(
    "status_output",
    [
        " M scripts/progressive_s1_analysis.py\n",
        "M  scripts/progressive_s1_analysis.py\n",
        "?? scripts/progressive_s1_analysis.py\n",
    ],
)
def test_live_campaign_runtime_rejects_dirty_runtime_inventory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    status_output: str,
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "dirty-runtime-message.txt"
    message.write_text("Dirty runtime must not authorize work.\n", encoding="utf-8")
    clean_completed = campaign._completed

    def dirty_status(argv: object) -> object:
        arguments = [str(value) for value in argv]
        if "status" in arguments and "--porcelain" in arguments:
            return _Completed(arguments, 0, status_output)
        return clean_completed(arguments)

    monkeypatch.setattr(campaign, "_completed", dirty_status)

    with pytest.raises(ValueError, match="live campaign runtime.*dirty"):
        campaign.authorize_campaign(
            campaign_root, preflight_root, "anchor", message, 4
        )
    assert not campaign._fixed_authorization_path(campaign_root, "anchor").exists()
```

- [ ] **Step 4: Run the command-gate tests and confirm RED**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "runtime_newer or newer_runtime or dirty_runtime_inventory" -v
```

Expected: the mutation cases reach their older command-specific errors or writes instead of the shared live-runtime error. The preflight case should already block and acts as a characterization test.

- [ ] **Step 5: Implement the centralized runtime gate**

Add after `_runtime_inventory`:

```python
def _require_live_runtime(
    expected_commit: str,
    expected_inventory: object,
    label: str,
) -> None:
    current_commit = _git_head(IMPLEMENTATION_ROOT)
    if current_commit != expected_commit:
        raise ValueError(f"{label} live campaign runtime commit mismatch")
    status = _completed(
        (
            "git", "-C", str(IMPLEMENTATION_ROOT), "status", "--porcelain", "--",
            *RUNTIME_FILES,
        )
    )
    if int(getattr(status, "returncode")) != 0 or str(getattr(status, "stdout", "")):
        raise ValueError(f"{label} live campaign runtime is dirty")
    observed = _runtime_inventory(current_commit)
    if not isinstance(expected_inventory, list) or observed != expected_inventory:
        raise ValueError(f"{label} live campaign runtime inventory mismatch")


def _require_live_campaign_runtime(manifest: Mapping[str, object]) -> None:
    seed = manifest.get("campaign_seed")
    if not isinstance(seed, Mapping):
        raise ValueError("campaign manifest has no runtime seed")
    commit = seed.get("campaign_code_commit")
    if not isinstance(commit, str):
        raise ValueError("campaign manifest has no runtime commit")
    _require_live_runtime(commit, seed.get("campaign_code_inventory"), "campaign")
```

Keep `_lineage_audit`'s report-producing behavior for `preflight`; make its head, status, and inventory observations use the same ordering and meanings as `_require_live_runtime`. Preflight must publish a blocked report rather than raise when those observations fail.

- [ ] **Step 6: Place the gate before every mutation**

Inside the existing campaign lock and before the first command-specific write or process action:

- in `authorize_campaign`, call it immediately after `_validate_preflight` returns `manifest`;
- in `terminate_campaign`, call it immediately after `_validate_preflight` returns `manifest`;
- in `run_next`, call it immediately after `_validate_authorization` returns `manifest`;
- in `retry_attempt`, call it immediately after `_validated_manifest`;
- in `recover_attempt`, call `_validated_manifest`, then the gate, before ledger lookup or staging evaluation.

Do not call this campaign gate from `analyse_campaign`, `finalize_campaign`, or `verify_campaign`.

The inserted call shapes are:

```python
# authorize_campaign / terminate_campaign
manifest, preflight, _ = _validate_preflight(root, preflight_root)
_require_live_campaign_runtime(manifest)

# run_next
authorization, manifest, _ = _validate_authorization(root, authorization_path, phase)
_require_live_campaign_runtime(manifest)

# retry_attempt
manifest = _validated_manifest(root)
_require_live_campaign_runtime(manifest)

# recover_attempt
manifest = _validated_manifest(root)
_require_live_campaign_runtime(manifest)
ledger = _validated_ledger(root)
```

- [ ] **Step 7: Run command-state regression tests**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "runtime or authorization or termination or run_next or retry or recover or preflight" -v
```

Expected: all selected tests pass; `_NeverPopen.calls` remains empty in every failing-gate case.

- [ ] **Step 8: Commit Task 2**

```bash
git add scripts/run_progressive_s1_cross_sections.py tests/maxwell_modes/test_progressive_s1_campaign.py
git commit -m "fix: gate S1 mutations by frozen runtime"
```

---

### Task 3: Give analysis, report, and verification distinct execution identities

**Files:**
- Modify: `scripts/run_progressive_s1_cross_sections.py:1268-1325,2586-2650,7805-8040,8293-8350,8407-8585`
- Modify: `tests/maxwell_modes/test_progressive_s1_campaign.py:414-460,4756-4800,5414-5600,5920-6010`

**Interfaces:**
- Consumes: Task 1 historical `validate_source_ref`; Task 2 `_require_live_runtime`; existing `RUNTIME_FILES`, `_runtime_inventory`, `_validate_analysis_manifest`, `analyse_campaign`, `finalize_campaign`, and `verify_campaign`.
- Produces: `_validate_recorded_runtime_inventory(inventory: object, bases: Mapping[str, Path], label: str, expected_commit: str | None = None) -> str`; analysis/report validation independent of current HEAD; verifier equality with `report_code_inventory`.

- [ ] **Step 1: Extend the fake finish helper to represent an interruption exactly**

Change `_seed_finished_claim` in the campaign test file to accept:

```python
failure_outcome: str = "failed",
failure_exit_code: int | None = 2,
```

Pass `failure_outcome` and `failure_exit_code` to `_finish_payload` only when `accepted` is false; keep the current completed/zero values when accepted. Existing callers retain identical behavior.

- [ ] **Step 2: Write the failing old-campaign/new-analysis end-to-end test**

Add:

```python
def test_old_campaign_reaches_early_terminal_report_under_new_derived_runtime_without_solver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    _seed_anchor_attempts(campaign_root, authorization, count=3, accepted=True)
    ledger = campaign._validated_ledger(campaign_root)
    plan = _load(campaign_root / "invocation-plan.json")
    fourth = [item for item in plan["mandatory"] if item["phase"] == "anchor"][3]
    parents = campaign._anchor_phase_parents(
        campaign_root, authorization, _load(authorization)
    )
    _seed_finished_claim(
        campaign_root,
        authorization,
        "anchor",
        fourth,
        parents,
        accepted=False,
        failure_bundle_status="failed",
        failure_reason="forwarded-signal-15",
        failure_outcome="interrupted",
        failure_exit_code=-9,
        ledger=ledger,
    )
    before_claims = len(list((campaign_root / "ledger/events").glob("*-claim-*.json")))
    before_stable_files = {
        path.relative_to(campaign_root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in campaign_root.rglob("*")
        if path.is_file()
        and path.relative_to(campaign_root).parts[0] not in {"analyses", "reports"}
    }
    _git_checkout(runtime_root, DERIVED_RUNTIME_COMMIT)
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)

    anchor = campaign.analyse_campaign(campaign_root, preflight_root, "anchor")
    anchor_decision = _load(anchor / "anchor-decision.json")
    assert anchor_decision["claims_used"] == 4
    assert anchor_decision["main_enabled"] is False
    complete = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=anchor,
    )
    _git_checkout(runtime_root, REPORT_RUNTIME_COMMIT)
    report = campaign.finalize_campaign(campaign_root, complete)
    assert campaign.verify_campaign(campaign_root, report) == report
    assert len(list((campaign_root / "ledger/events").glob("*-claim-*.json"))) == before_claims == 4
    after_stable_files = {
        path.relative_to(campaign_root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in campaign_root.rglob("*")
        if path.is_file()
        and not path.relative_to(campaign_root).parts[0] in {"analyses", "reports"}
    }
    assert after_stable_files == before_stable_files
    assert never.calls == []
```

- [ ] **Step 3: Write failing historical-analysis and verifier-runtime tests**

Extend the same test after report publication:

```python
    anchor_manifest = _load(anchor / "analysis-manifest.json")
    assert {
        item["source_commit"]
        for item in anchor_manifest["analysis_seed"]["analysis_code_inventory"]
    } == {DERIVED_RUNTIME_COMMIT}
    report_manifest = _load(report / "report-manifest.json")
    assert {
        item["source_commit"]
        for item in report_manifest["report_seed"]["report_code_inventory"]
    } == {REPORT_RUNTIME_COMMIT}

    _git_checkout(runtime_root, CAMPAIGN_RUNTIME_COMMIT)
    assert campaign._validate_analysis_manifest(
        campaign_root, anchor, "anchor"
    )[0] == anchor_manifest
    with pytest.raises(ValueError, match="report live campaign runtime"):
        campaign.verify_campaign(campaign_root, report)
    _git_checkout(runtime_root, REPORT_RUNTIME_COMMIT)
    assert campaign.verify_campaign(campaign_root, report) == report

    monkeypatch.setattr(campaign, "_RUN", _FakeRunner(dirty=True))
    with pytest.raises(ValueError, match="report live campaign runtime is dirty"):
        campaign.verify_campaign(campaign_root, report)
    monkeypatch.setattr(campaign, "_RUN", _FakeRunner())
    assert campaign.verify_campaign(campaign_root, report) == report
```

Add this focused inventory-consistency test separately:

```python
def test_recorded_runtime_inventory_requires_one_historical_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    campaign_root = _materialize(tmp_path, monkeypatch)
    manifest = _load(campaign_root / "campaign-manifest.json")
    inventory = json.loads(
        json.dumps(manifest["campaign_seed"]["campaign_code_inventory"])
    )
    _git_checkout(runtime_root, DERIVED_RUNTIME_COMMIT)
    first_path = runtime_root / campaign.RUNTIME_FILES[0]
    inventory[0] = campaign.source_ref(
        "implementation-worktree",
        runtime_root,
        first_path,
        DERIVED_RUNTIME_COMMIT,
    )
    bases = {
        key: Path(value) for key, value in manifest["source_bases"].items()
    }

    with pytest.raises(ValueError, match="single commit"):
        campaign._validate_recorded_runtime_inventory(
            inventory, bases, "analysis"
        )
```

- [ ] **Step 4: Run derived-artifact tests and confirm RED**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "old_campaign_reaches or analysis_manifest_remains or single_commit" -v
```

Expected: the end-to-end test stops at campaign manifest identity under the newer checkout, and the historical analysis assertion fails because current code still compares its inventory to HEAD. `_NeverPopen.calls` remains empty.

- [ ] **Step 5: Implement one exact recorded-runtime inventory validator**

Add near `_runtime_inventory`:

```python
def _validate_recorded_runtime_inventory(
    inventory: object,
    bases: Mapping[str, Path],
    label: str,
    expected_commit: str | None = None,
) -> str:
    if (
        not isinstance(inventory, list)
        or len(inventory) != len(RUNTIME_FILES)
        or [record.get("path") for record in inventory if isinstance(record, Mapping)]
        != list(RUNTIME_FILES)
    ):
        raise ValueError(f"{label} code inventory is not the fixed three-file inventory")
    commits: set[str] = set()
    for reference in inventory:
        validate_source_ref(reference, bases)
        if not isinstance(reference, Mapping) or reference.get("base_role") != "implementation-worktree":
            raise ValueError(f"{label} code inventory has the wrong source role")
        commit = reference.get("source_commit")
        if not isinstance(commit, str):
            raise ValueError(f"{label} code inventory has no source commit")
        commits.add(commit)
    if len(commits) != 1:
        raise ValueError(f"{label} code inventory does not use a single commit")
    commit = next(iter(commits))
    if expected_commit is not None and commit != expected_commit:
        raise ValueError(f"{label} code inventory has the wrong source commit")
    return commit
```

Use it in campaign manifest validation with the frozen `campaign_code_commit`, in `_validate_analysis_manifest` with no current-HEAD comparison, and in report validation with no current-HEAD comparison. Preserve the existing blocker/error vocabulary at public manifest boundaries by translating helper failures to the current campaign blocker prefix where required.

The analysis/report call shapes are:

```python
analysis_commit = _validate_recorded_runtime_inventory(
    seed["analysis_code_inventory"], base_paths, "analysis"
)
report_commit = _validate_recorded_runtime_inventory(
    report_seed["report_code_inventory"], bases, "report"
)
```

`analysis_commit` is intentionally not compared with `_git_head`. `report_commit` is passed to the verification gate in Step 6.

- [ ] **Step 6: Bind creation and verification to the recorded runtime**

- Keep `analyse_campaign`'s `_runtime_inventory(_git_head(IMPLEMENTATION_ROOT))`; Task 1 now proves those current bytes belong to that commit and rejects dirty runtime members before publication.
- Keep `finalize_campaign`'s equivalent report inventory creation.
- In `verify_campaign`, capture the commit returned by `_validate_recorded_runtime_inventory(report_code_inventory, bases, "report")`, then call `_require_live_runtime(report_commit, report_code_inventory, "report")` before semantic recomputation.
- Do not compare campaign or analysis commits with current HEAD in derived-artifact validation.
- Do not call the frozen campaign runtime gate from any of these three derived commands.

- [ ] **Step 7: Run focused derived-artifact and report tests**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "old_campaign_reaches or analysis_seed or analysis_manifest or finalize or report or verify" -v
```

Expected: all selected tests pass; the exact four-claim early-terminal integration reaches report verification twice under the report runtime and never calls `_POPEN`.

- [ ] **Step 8: Run the focused provenance file again**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_provenance.py -v
```

Expected: all tests pass.

- [ ] **Step 9: Commit Task 3**

```bash
git add scripts/run_progressive_s1_cross_sections.py tests/maxwell_modes/test_progressive_s1_campaign.py
git commit -m "fix: separate S1 derived artifact provenance"
```

---

### Task 4: Run full zero-solver verification and independent code review

**Files:**
- Verify: `scripts/progressive_s1_analysis.py`
- Verify: `scripts/run_progressive_s1_cross_sections.py`
- Verify: `tests/maxwell_modes/test_progressive_s1_provenance.py`
- Verify: `tests/maxwell_modes/test_progressive_s1_campaign.py`

**Interfaces:**
- Consumes: all Task 1-3 commits.
- Produces: fresh complete-suite evidence, clean review findings, and one reviewed repair HEAD suitable for active-campaign analysis/report inventory.

- [ ] **Step 1: Confirm only intended files changed and commits are clean**

Run:

```bash
S1_PROVENANCE_PLAN_BASE="$(git log -1 --format=%H -- docs/superpowers/plans/2026-08-25-s1-historical-provenance-recovery-implementation-plan.md)"
git status --short
git log --oneline "$S1_PROVENANCE_PLAN_BASE"..HEAD
git diff --check "$S1_PROVENANCE_PLAN_BASE"..HEAD
git diff --stat "$S1_PROVENANCE_PLAN_BASE"..HEAD
```

Expected: clean worktree; three task commits; only the two existing runtime scripts and two named test files differ; no whitespace errors.

- [ ] **Step 2: Run the complete campaign suite**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -v
```

Expected: all campaign tests pass. Every producer is fake and no real eigensolve runs.

- [ ] **Step 3: Run the complete analysis suite**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_analysis.py -v
```

Expected: all analysis tests pass.

- [ ] **Step 4: Run the complete contract and provenance suites**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_contract.py tests/maxwell_modes/test_progressive_s1_provenance.py -v
```

Expected: all selected tests pass.

- [ ] **Step 5: Request a scoped independent code review**

Invoke `superpowers:requesting-code-review` over the plan commit returned by `git log -1 --format=%H -- docs/superpowers/plans/2026-08-25-s1-historical-provenance-recovery-implementation-plan.md` through `HEAD`. The reviewer must check:

- repository Git plumbing cannot be redirected through paths, revision syntax, symlinks, submodules, or a caller-selected base;
- historical validation never reads mutable repository file bytes;
- every campaign mutation gates current HEAD, status, and exact runtime inventory before a side effect;
- analysis and report validation never require their historical commit to equal current HEAD;
- verification does require current runtime equality with the report inventory;
- the existing manifest schemas, IDs, authority semantics, and zero-solver early-terminal behavior are unchanged.

Address Critical and Important findings with a new failing test, minimal fix, focused rerun, and one fix commit. Re-request scoped review of only the fix delta. Record Minor findings without expanding scope unless they threaten the active recovery.

- [ ] **Step 6: Re-run every complete suite after the final review fix**

Repeat Steps 2-4 from the final reviewed HEAD. Do not use earlier test output as completion evidence.

- [ ] **Step 7: Verify the active campaign is still untouched**

Run:

```bash
find /home/guoba/projects/summer-research/maxwell-results/progressive-s1-cross-sections/s1c-70579acaf736d89dee0aa0b114a06e86fb35e9be0e889f5e36a3d7ce97652e1f/ledger/events -maxdepth 1 -type f -name '*-claim-*.json' -print | sort
find /home/guoba/projects/summer-research/maxwell-results/progressive-s1-cross-sections/s1c-70579acaf736d89dee0aa0b114a06e86fb35e9be0e889f5e36a3d7ce97652e1f/bundles -mindepth 1 -maxdepth 1 -type d -print | sort
find /home/guoba/projects/summer-research/maxwell-results/progressive-s1-cross-sections/s1c-70579acaf736d89dee0aa0b114a06e86fb35e9be0e889f5e36a3d7ce97652e1f -maxdepth 1 -type d -name 'analyses' -o -name 'reports'
```

Expected: exactly four claims, exactly three bundles, and no `analyses` or `reports` directory.

---

### Task 5: Recover and finalize the active campaign without an eigensolve

**Files:**
- Create externally through the campaign CLI: content-addressed directories below `analyses/` and `reports/authoritative/` in the existing active campaign.
- Do not modify repository files.

**Interfaces:**
- Consumes: reviewed clean Task 4 HEAD, active campaign `s1c-70579acaf736d89dee0aa0b114a06e86fb35e9be0e889f5e36a3d7ce97652e1f`, accepted preflight, four immutable anchor finishes, and three accepted bundles.
- Produces: anchor analysis, early-terminal complete analysis, authoritative report, successful verification, and an audit proving no new claim/spawn/attempt/bundle or mutation of pre-existing evidence.

- [ ] **Step 1: Establish exact paths and the immutable baseline in one shell**

```bash
S1_ACTIVE_CAMPAIGN=/home/guoba/projects/summer-research/maxwell-results/progressive-s1-cross-sections/s1c-70579acaf736d89dee0aa0b114a06e86fb35e9be0e889f5e36a3d7ce97652e1f
S1_ACTIVE_PREFLIGHT="$S1_ACTIVE_CAMPAIGN/preflight/authoritative"
test -z "$(git status --short)"
test "$(find "$S1_ACTIVE_CAMPAIGN/ledger/events" -maxdepth 1 -type f -name '*-claim-*.json' | wc -l)" -eq 4
test "$(find "$S1_ACTIVE_CAMPAIGN/ledger/events" -maxdepth 1 -type f -name '*-spawn-*.json' | wc -l)" -eq 4
test "$(find "$S1_ACTIVE_CAMPAIGN/bundles" -mindepth 1 -maxdepth 1 -type d | wc -l)" -eq 3
test ! -e "$S1_ACTIVE_CAMPAIGN/analyses"
test ! -e "$S1_ACTIVE_CAMPAIGN/reports"
S1_PREEXISTING_HASHES="$(find "$S1_ACTIVE_CAMPAIGN" -type f -print0 | sort -z | xargs -0 sha256sum)"
S1_PREEXISTING_CLAIMS="$(find "$S1_ACTIVE_CAMPAIGN/ledger/events" -maxdepth 1 -type f -name '*-claim-*.json' -print | sort)"
S1_PREEXISTING_SPAWNS="$(find "$S1_ACTIVE_CAMPAIGN/ledger/events" -maxdepth 1 -type f -name '*-spawn-*.json' -print | sort)"
S1_PREEXISTING_ATTEMPTS="$(find "$S1_ACTIVE_CAMPAIGN/attempts" -mindepth 1 -maxdepth 1 -type d -print | sort)"
S1_PREEXISTING_BUNDLES="$(find "$S1_ACTIVE_CAMPAIGN/bundles" -mindepth 1 -maxdepth 1 -type d -print | sort)"
```

Keep this shell alive through Step 7 so the baseline variables remain available. If any assertion fails, stop before running a campaign command.

- [ ] **Step 2: Publish anchor analysis only**

```bash
S1_ANCHOR_ANALYSIS="$(PYTHONPATH=. .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py analyse --campaign-root "$S1_ACTIVE_CAMPAIGN" --preflight-root "$S1_ACTIVE_PREFLIGHT" --scope anchor)"
test -f "$S1_ANCHOR_ANALYSIS/analysis-manifest.json"
test -f "$S1_ANCHOR_ANALYSIS/anchor-decision.json"
```

Inspect the decision without editing it:

```bash
.environments/maxwell-2d/bin/python -c 'import json,sys; d=json.load(open(sys.argv[1], encoding="utf-8")); assert d["claims_used"] == 4; assert d["main_enabled"] is False; print(d["conclusion"], d["reason_code"])' "$S1_ANCHOR_ANALYSIS/anchor-decision.json"
```

Expected: four claims are represented and main execution remains disabled.

- [ ] **Step 3: Publish the explicit-parent early-terminal complete analysis**

```bash
S1_COMPLETE_ANALYSIS="$(PYTHONPATH=. .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py analyse --campaign-root "$S1_ACTIVE_CAMPAIGN" --preflight-root "$S1_ACTIVE_PREFLIGHT" --scope complete --parent-analysis-root "$S1_ANCHOR_ANALYSIS")"
test -f "$S1_COMPLETE_ANALYSIS/analysis-manifest.json"
test -f "$S1_COMPLETE_ANALYSIS/qualification-evidence.json"
test -f "$S1_COMPLETE_ANALYSIS/stage-report-zh.md"
```

- [ ] **Step 4: Finalize the authoritative report**

```bash
S1_REPORT_ROOT="$(PYTHONPATH=. .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py finalize --campaign-root "$S1_ACTIVE_CAMPAIGN" --analysis-root "$S1_COMPLETE_ANALYSIS")"
test "$S1_REPORT_ROOT" = "$S1_ACTIVE_CAMPAIGN/reports/authoritative"
test -f "$S1_REPORT_ROOT/terminal-authority.json"
test -f "$S1_REPORT_ROOT/next-stage-decision.json"
```

- [ ] **Step 5: Independently verify under the report runtime**

```bash
S1_VERIFIED_ROOT="$(PYTHONPATH=. .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py verify --campaign-root "$S1_ACTIVE_CAMPAIGN" --report-root "$S1_REPORT_ROOT")"
test "$S1_VERIFIED_ROOT" = "$S1_REPORT_ROOT"
```

- [ ] **Step 6: Audit runtime identities and terminal authority**

```bash
S1_REPAIR_COMMIT="$(git rev-parse HEAD)"
.environments/maxwell-2d/bin/python -c 'import json,sys; a=json.load(open(sys.argv[1], encoding="utf-8")); r=json.load(open(sys.argv[2], encoding="utf-8")); expected=sys.argv[3]; assert {x["source_commit"] for x in a["analysis_seed"]["analysis_code_inventory"]} == {expected}; assert {x["source_commit"] for x in r["report_seed"]["report_code_inventory"]} == {expected}; print(expected)' "$S1_ANCHOR_ANALYSIS/analysis-manifest.json" "$S1_REPORT_ROOT/report-manifest.json" "$S1_REPAIR_COMMIT"
.environments/maxwell-2d/bin/python -c 'import json,sys; a=json.load(open(sys.argv[1], encoding="utf-8")); d=json.load(open(sys.argv[2], encoding="utf-8")); assert a["report_id"] == d["report_id"]; assert a["decision"]["sha256"]; print(a["authority_id"], d["decision"], d["decision_id"])' "$S1_REPORT_ROOT/terminal-authority.json" "$S1_REPORT_ROOT/next-stage-decision.json"
```

- [ ] **Step 7: Prove no solver-side or pre-existing evidence changed**

```bash
test "$S1_PREEXISTING_CLAIMS" = "$(find "$S1_ACTIVE_CAMPAIGN/ledger/events" -maxdepth 1 -type f -name '*-claim-*.json' -print | sort)"
test "$S1_PREEXISTING_SPAWNS" = "$(find "$S1_ACTIVE_CAMPAIGN/ledger/events" -maxdepth 1 -type f -name '*-spawn-*.json' -print | sort)"
test "$S1_PREEXISTING_ATTEMPTS" = "$(find "$S1_ACTIVE_CAMPAIGN/attempts" -mindepth 1 -maxdepth 1 -type d -print | sort)"
test "$S1_PREEXISTING_BUNDLES" = "$(find "$S1_ACTIVE_CAMPAIGN/bundles" -mindepth 1 -maxdepth 1 -type d -print | sort)"
S1_POST_EXISTING_HASHES="$(find "$S1_ACTIVE_CAMPAIGN" -type f ! -path "$S1_ACTIVE_CAMPAIGN/analyses/*" ! -path "$S1_ACTIVE_CAMPAIGN/reports/*" -print0 | sort -z | xargs -0 sha256sum)"
test "$S1_PREEXISTING_HASHES" = "$S1_POST_EXISTING_HASHES"
test -z "$(git status --short)"
```

Expected: claim, spawn, attempt, and bundle sets are byte-for-byte unchanged; all files that existed before recovery have the same hashes; only new `analyses/` and `reports/` artifacts exist; repository worktree remains clean.

- [ ] **Step 8: Record the final handoff**

Report the reviewed repair commit, anchor/complete analysis IDs, report/authority/decision IDs, final decision, test counts, four-claim/three-bundle counts, and zero-new-spawn audit. This operational task intentionally has no repository commit because its outputs are immutable external campaign evidence.
