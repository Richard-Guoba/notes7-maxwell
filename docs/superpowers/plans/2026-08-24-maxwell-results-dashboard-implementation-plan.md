# Maxwell 结果总览与 S1 零求解绘图实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不调用 Maxwell/Meep/FEM eigensolver、不移动或改写既有结果的前提下，为 `maxwell-results` 建立一个按“阶段 → 几何族 → 物理参数案例 → 数值验证”浏览的中文 dashboard；S0 复用 166 个 bundle 的现成几何图和 `|Ez|` 场图，S1 仅从 3 个现有 `fields.npz` 离线生成模式图。

**Architecture:** 仓库内新增一个只读 extraction/render/verification 工具和冻结 source registry。工具先验证 source manifest/hash，再把 S0 与 S1 投影为分层 dataclass，随后在 results root 的同层 hidden staging 生成 CSV、Markdown 和 S1 PNG；独立 verifier 检查计数、状态层次、链接、图片、哈希和零求解快照，全部通过后才把 dashboard 目录原子 rename 到最终位置。根 README 是 hash-bound、可幂等恢复的独立入口发布，不与目录 rename 冒充单一原子事务。原始 campaign bundles 始终是权威证据，dashboard 只是可重建的展示层。

**Tech Stack:** Python 3.12 标准库、NumPy 2.5.2、Matplotlib 3.11.1（Agg backend）、meshio 5.3.5、pytest、JSON/CSV/NPZ/Markdown/PNG、Git worktree。

**Spec:** `docs/superpowers/specs/2026-08-24-maxwell-results-organization-and-visualization-design.md`

## Global Constraints

- 本计划的 solver invocation budget 固定为 **0**；禁止执行 `notes7-modes solve/converge`、Meep、FEMWELL eigensolve、launcher、research runner 或任何会新增 ledger claim 的命令。
- S1 图片只读取当前 3 个 accepted bundle；`d6-fine` interrupted attempt 没有 fields，只显示 unavailable，绝不补算。
- 不修改 solver、schema、normalization、campaign、bundle、manifest、ledger、`final-2d-summary` 或历史 `wp08*`/`wp09*` 证据。
- 不移动、重命名、删除或覆盖 `maxwell-results` 中任何现有 source 文件。发布过程只可新建一个具名 hidden review staging、最终 `README.md` 和 `00-research-dashboard/`；staging 经验证后以同文件系统 rename 变成最终目录。已有目标只有在内容与待发布 manifest 完全相同时可作幂等恢复，否则 publisher 必须拒绝。
- 当前 commander worktree 含用户已有的 modified/untracked 文件；实施必须先使用 `superpowers:using-git-worktrees`，从 `feature/maxwell-solver` 已提交 tip 建立新的 sibling worktree，不携带这些未提交改动。
- 不安装依赖；固定使用 `/home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python`，运行绘图时设置 `MPLBACKEND=Agg` 和可写的 `MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig`。
- 禁止 repository-wide pytest；只运行本计划新增的 dashboard tests。
- S0 图片语义固定为 2D scalar driven scattering `|Ez|`，S1 图片语义固定为 full-vector cross-section eigenmode；二者都不能称为 `Psi`。
- S1 在没有 authoritative analysis 时只显示 producer `raw_mode_index`，所有 mode track、principal identity、field overlap 和 anchor convergence 都保持 `pending`；dashboard 不计算或推断它们。
- S1 的 transmission、reflection、device insertion loss、S matrix 和 unitarity 为 `not applicable`。S0 的小 power residual 只能称 single-input closure，不能称 full S unitarity。
- 缺失值必须保持 `not available`、`not applicable` 或 `pending`，不得转成数值零。
- accepted bundle、design qualification 和 stage conclusion 是不同状态层；dashboard 不重新判定科学门槛。
- 所有未来 S2–S9 实施计划必须引用设计规格第 8 节，并在 analysis 后、terminal finalize 前安排独立零 solver 绘图任务；本计划不修改已经冻结的 S1 campaign spec/plan/hash。

---

## 0. 文件和职责映射

### 0.1 仓库内新增文件

```text
docs/
├── maxwell-results-dashboard-sources.json
└── maxwell-results-dashboard-publication.json       # Task 8 发布后创建
scripts/
├── build_maxwell_results_dashboard.py               # thin CLI entry point
└── maxwell_results_dashboard/
    ├── __init__.py
    ├── models.py                                     # typed rows、availability、identity
    ├── sources.py                                    # safe paths、hash/manifest、source snapshot
    ├── s0.py                                         # 166-row S0 extraction/grouping
    ├── s1.py                                         # ledger/bundle/raw-mode extraction
    ├── plots.py                                      # S1-only offline plotting
    ├── render.py                                     # CSV/Markdown/tree generation
    ├── verify.py                                     # semantic/link/hash/zero-solver verifier
    └── cli.py                                        # inspect/build/verify/publish commands
tests/maxwell_results_dashboard/
├── conftest.py
├── test_models.py
├── test_sources.py
├── test_s0.py
├── test_s1.py
├── test_plots.py
├── test_render.py
├── test_verify.py
└── test_cli.py
```

### 0.2 发布目录

```text
/home/guoba/projects/summer-research/maxwell-results/
├── README.md
└── 00-research-dashboard/
    ├── README-zh.md
    ├── stage-summary.csv
    ├── physical-cases.csv
    ├── all-validations.csv
    ├── dashboard-manifest.json
    ├── root-entrypoint.md
    ├── source-snapshot-before.json
    ├── source-snapshot-after-build.json
    ├── S0-completed-2d/
    │   ├── README-zh.md
    │   ├── stage-summary.csv
    │   ├── parameter-maps.md
    │   └── geometries/{family_slug}/
    │       ├── README-zh.md
    │       └── cases/{physical_case_key}/README-zh.md
    ├── S1-cross-sections/
    │   ├── README-zh.md
    │   ├── stage-summary.csv
    │   └── geometries/rectangle-anchor/
    │       ├── README-zh.md
    │       ├── cases/{physical_case_key}/README-zh.md
    │       └── images/*.png
    └── historical-evidence/README-zh.md
```

S0 的 332 张逐 bundle 图片不复制；Markdown 用相对路径直接嵌入原 bundle 的 `permittivity.png` 和 `field_ez_magnitude.png`。S1 新 PNG 仅写入 dashboard。

### 0.3 固定 CSV schema

`stage-summary.csv` 列顺序固定为：

```text
stage_id,stage_name,physics_problem,geometry_family_count,physical_case_count,
validation_attempt_count,completed_bundle_count,interrupted_attempt_count,
stage_state,stage_decision,stage_conclusion,evidence_path
```

`physical-cases.csv` 列顺序固定为：

```text
physical_case_key,stage_id,geometry_family,topology,display_name,case_aliases,
dimensional_model,wavelength_um,materials_json,polarization,target_mode,
geometry_parameters_json,attempt_count,completed_bundle_count,best_evidence_tier,
design_qualification,qualification_reason,stage_conclusion,case_page
```

`all-validations.csv` 列顺序固定为：

```text
invocation_key,physical_case_key,stage_id,campaign_id,case_id,validation_id,
changed_factor,attempt_ordinal,attempt_state,bundle_status,source_archived_status,
design_qualification,stage_decision,evidence_tier,resolution,core_mesh_um,
cladding_mesh_um,domain_width_um,domain_height_um,element_order,field_grid_points,
pml_um,padding_um,monitor_position,transmission,reflection,power_residual,
metric_definition_id,configured_modal_bands,power_closure_definition,
insertion_loss_db,insertion_loss_definition,corrected_purity,
screening_purity_band1_only,purity_definition,higher_order_propagating_fraction,
phase_rad,split_fraction,imbalance,raw_power_overshoot,raw_mode_index,bound,effective_index_real,
effective_index_imag,eigenpair_residual,power_error,effective_area_um2,
confinement_factor,polarization_fraction_te,field_overlap,runtime_seconds,
failure_reason,input_path,result_path,fields_path,geometry_image_path,
field_primary_image_path,field_components_image_path,manifest_path
```

每个 metric cell 只能是 canonical finite number、boolean 或四个标记之一：`not available`、`not applicable`、`pending`、`value in linked mode table`。S1 每个 attempt 在 `all-validations.csv` 占一行，八模式详情在案例页和该案例目录的 `mode-table.csv` 展开，避免把一次 eigensolve 错报成八次 solver invocation。

所有以 `_path` 结尾的 CSV cell 以及 `case_page` 均为 **logical results-root-relative POSIX path**，包括 dashboard 自己生成的 S1 图片和案例页；禁止 absolute path、`..`、symlink escape。Source path 直接以 `/home/guoba/projects/summer-research/maxwell-results` 为 base resolve。以 `00-research-dashboard/` 开头的 internal path 在 pre-publication verify 时把该首段投影到 exact hidden staging root，发布后则正常从 results root resolve；CSV bytes 在 rename 前后不改。因此同一列不因 source/internal 产物而改变语义基准。

S0 的 `metric_definition_id` 至少区分 `screening-band1` 与 `qualified-bands1-to-4`。同一案例页按 `metric_definition_id + campaign_id` 分组展示；任何参数图、排行、相邻 drift 或跨 validation 汇总只能在定义 ID 相同的组内进行。`configured_modal_bands` 来自 exact input ports；`screening_purity_band1_only` 和 `corrected_purity` 分列保存，不能互相填充。

---

## Task 1: 建立隔离工作树、冻结 source registry 和核心数据模型

**Files:**

- Create: `docs/maxwell-results-dashboard-sources.json`
- Create: `scripts/maxwell_results_dashboard/__init__.py`
- Create: `scripts/maxwell_results_dashboard/models.py`
- Create: `tests/maxwell_results_dashboard/conftest.py`
- Create: `tests/maxwell_results_dashboard/test_models.py`

- [ ] **Step 1: 建立独立实施 worktree**

在 commander worktree 中确认 plan 已提交，然后执行：

```bash
git worktree add -b feature/maxwell-results-dashboard \
  /home/guoba/projects/summer-research/.worktrees/maxwell-results-dashboard \
  feature/maxwell-solver
git -C /home/guoba/projects/summer-research/.worktrees/maxwell-results-dashboard status --short
```

预期：新 worktree `status --short` 无输出；commander worktree 的已有 modified/untracked 文件保持原样。

- [ ] **Step 2: 写冻结 source registry**

registry 使用相对 results-root 的路径，并固定以下权威来源与计数：

```json
{
  "schema_version": 1,
  "kind": "maxwell-results-dashboard-source-registry",
  "s0": {
    "stage_id": "S0-completed-2d",
    "results_index": {
      "path": "final-2d-summary/results-index.csv",
      "sha256": "fcb25b5c9583934f3b4864ba1f28220fcfd4c083151e6467f5f27bf442f06253"
    },
    "convergence_summary": {
      "path": "final-2d-summary/convergence-summary.csv",
      "sha256": "eccf71dc4fedf0dd32e82205ed86492f0ec593e57101fc6f04197708ab897974"
    },
    "generation_manifest": {
      "path": "final-2d-summary/generation-manifest.json",
      "sha256": "26feee524c71a642934240b8ff6971f79cc9c11c66e230d4222d2af7710d7b1d"
    },
    "research_summary": {
      "path": "final-2d-summary/research-summary-zh.md",
      "sha256": "6ce62427bd6ff5204c276077183a5a73c2fcc9a38c32d37dbdb1f53e1bfaabc2"
    },
    "field_atlas": {
      "path": "final-2d-summary/field-atlas.md",
      "sha256": "2d0d2263cbc6da872b5895c4c6d34fe9b3d90710cea11e8745da4af144e0bf94"
    },
    "field_atlas_images": {
      "path": "final-2d-summary/fields",
      "expected_file_count": 10,
      "aggregate_sha256": "159c26d3f106fa0cf7f0b899d19c8a86dfc1bbc360add3b791d89b85b231d697"
    },
    "parameter_maps": {
      "path": "final-2d-summary/parameter-maps",
      "expected_file_count": 31,
      "aggregate_sha256": "cd8e56e5ea3437b38e3450801e595e3b47fef2b621bcc13a9316c81122cffcd9"
    },
    "campaigns": [
      {"id": "master-minimum-2d", "expected_bundles": 43},
      {"id": "master-convergence-2d", "expected_bundles": 21},
      {"id": "master-dc-refinement-2d", "expected_bundles": 54},
      {"id": "master-mmi-refinement-2d", "expected_bundles": 21},
      {"id": "master-y-refinement-2d", "expected_bundles": 21},
      {"id": "master-sine-sensitivity-2d", "expected_bundles": 6}
    ],
    "campaign_metric_definition_ids": {
      "master-minimum-2d": "screening-band1",
      "master-convergence-2d": "qualified-bands1-to-4",
      "master-dc-refinement-2d": "qualified-bands1-to-4",
      "master-mmi-refinement-2d": "qualified-bands1-to-4",
      "master-y-refinement-2d": "qualified-bands1-to-4",
      "master-sine-sensitivity-2d": "qualified-bands1-to-4"
    },
    "metric_definitions": {
      "screening-band1": {
        "coverage": "configured physical-port band 1 only",
        "power_closure": "single-input archived T/R/unmonitored accounting under screening coverage",
        "insertion_loss": "archived screening insertion_loss_db under the configured band-1 modal ledger",
        "purity": "screening intended-band-1 purity; corrected bands-1-to-4 purity unavailable",
        "comparison_scope": "within this definition only"
      },
      "qualified-bands1-to-4": {
        "coverage": "configured physical-port bands 1 through 4 with propagating-mode accounting",
        "power_closure": "single-input archived T/R/unmonitored accounting with configured bands 1 through 4",
        "insertion_loss": "archived qualification insertion_loss_db under corrected forward modal accounting",
        "purity": "corrected intended-mode purity over propagating configured bands",
        "comparison_scope": "within this definition only"
      }
    },
    "expected_validation_rows": 166,
    "expected_physical_cases": 75,
    "expected_existing_geometry_images": 166,
    "expected_existing_field_images": 166
  },
  "s1": {
    "stage_id": "S1-cross-sections",
    "campaign_id": "s1c-70579acaf736d89dee0aa0b114a06e86fb35e9be0e889f5e36a3d7ce97652e1f",
    "campaign_path": "progressive-s1-cross-sections/s1c-70579acaf736d89dee0aa0b114a06e86fb35e9be0e889f5e36a3d7ce97652e1f",
    "campaign_manifest_sha256": "147ca01245b6789ce7e7ff907d76f8ce7a3f9f0c1d6a6bb817ebd192b6c19d23",
    "expected_claims": 4,
    "expected_completed_bundles": 3,
    "expected_interrupted_attempts": 1,
    "expected_modes_per_bundle": 8,
    "expected_field_components": ["Ex", "Ey", "Ez", "Hx", "Hy", "Hz"]
  },
  "historical_prefixes": ["wp08", "wp09"]
}
```

两个 directory aggregate 都按 UTF-8 filename 排序，对每个普通文件拼接 `sha256 + two spaces + filename + newline`，再对整段 UTF-8 bytes 取 SHA-256；目录内 symlink、子目录或额外文件均使 pin 失败。

- [ ] **Step 3: 先写失败的数据模型测试**

测试以下不可变合同：

```python
def test_missing_metric_states_do_not_serialize_as_zero() -> None:
    assert DisplayCell.not_available().to_csv() == "not available"
    assert DisplayCell.not_applicable().to_csv() == "not applicable"
    assert DisplayCell.pending().to_csv() == "pending"
    assert DisplayCell.value(0.0).to_csv() == "0"

def test_invocation_key_includes_attempt_ordinal() -> None:
    first = make_invocation_key("pc-abc", "campaign", "R18", 1)
    retry = make_invocation_key("pc-abc", "campaign", "R18", 2)
    assert first != retry

def test_status_layers_are_independent() -> None:
    row = ValidationRecord(
        invocation_key="iv-test",
        physical_case_key="pc-test",
        stage_id="S1-cross-sections",
        campaign_id="campaign",
        case_id="case",
        validation_id="m1-fine",
        changed_factor="mesh",
        attempt_ordinal=1,
        attempt_state="completed",
        bundle_status="accepted",
        source_archived_status="accepted",
        design_qualification="pending",
        stage_decision="pending",
        evidence_tier="screening",
    )
    assert row.bundle_status == "accepted"
    assert row.design_qualification == "pending"
```

运行：

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_models.py -q
```

预期：因 `models.py` 尚未实现而失败。

- [ ] **Step 4: 实现 typed model 和 canonical keys**

`models.py` 必须提供：

```python
Availability = Literal["value", "not available", "not applicable", "pending"]

@dataclass(frozen=True)
class DisplayCell:
    availability: Availability
    value: str | int | float | bool | None
    unit: str | None

@dataclass(frozen=True)
class SourceRef:
    relative_path: str
    bytes: int
    sha256: str

@dataclass(frozen=True)
class PhysicalCaseRecord:
    physical_case_key: str
    stage_id: str
    geometry_family: str
    topology: str
    display_name: str
    case_aliases: tuple[str, ...]
    physics: Mapping[str, object]
    design_qualification: str
    qualification_reason: str

@dataclass(frozen=True)
class ValidationRecord:
    invocation_key: str
    physical_case_key: str
    stage_id: str
    campaign_id: str
    case_id: str
    validation_id: str
    changed_factor: str
    attempt_ordinal: int
    attempt_state: str
    bundle_status: str
    source_archived_status: str
    design_qualification: str
    stage_decision: str
    evidence_tier: str
```

`DisplayCell.value` 拒绝 NaN/Inf；`physical_case_key` 为 `pc-` 加 canonical physics JSON 的 SHA-256；`invocation_key` 为 `iv-` 加四元 seed 的 SHA-256。所有 JSON 使用 `sort_keys=True,separators=(",", ":"),ensure_ascii=False,allow_nan=False`。

- [ ] **Step 5: 运行 focused tests 并提交**

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_models.py -q
git diff --check
git add docs/maxwell-results-dashboard-sources.json \
  scripts/maxwell_results_dashboard/__init__.py \
  scripts/maxwell_results_dashboard/models.py \
  tests/maxwell_results_dashboard/conftest.py \
  tests/maxwell_results_dashboard/test_models.py
git commit -m "feat: define Maxwell results dashboard contracts"
```

预期：focused tests 全部通过；提交只包含本 Task 文件。

---

## Task 2: 只读 source、manifest 和零求解快照验证

**Files:**

- Create: `scripts/maxwell_results_dashboard/sources.py`
- Create: `tests/maxwell_results_dashboard/test_sources.py`
- Modify: `tests/maxwell_results_dashboard/conftest.py`

- [ ] **Step 1: 写失败的 source-verification tests**

覆盖两种 manifest schema：S0 的 `files: list[{path,bytes,sha256}]` 和 S1 的 `files: dict[name,{bytes,sha256}]`。测试必须证明：

- 正常 bundle 的每个引用文件 bytes/hash 匹配；
- `../`、absolute path、symlink、越出 results root 的引用被拒绝；
- hash mismatch 不消费该 bundle；
- source snapshot 记录 S0 166 个 bundle manifest 和 S1 campaign/ledger/bundle files；
- snapshot diff 能检测新增 ledger claim/event；
- 模块没有 subprocess、solver 或 launcher 路径。

核心测试：

```python
def test_snapshot_diff_rejects_new_solver_claim(tmp_path: Path) -> None:
    before = snapshot_sources(tmp_path, fixture_registry())
    write_claim_event(tmp_path, ordinal=5)
    after = snapshot_sources(tmp_path, fixture_registry())
    with pytest.raises(SourceMutationError, match="ledger event set changed"):
        assert_zero_solver_delta(before, after)

def test_manifest_rejects_path_escape(tmp_path: Path) -> None:
    bundle = make_s0_bundle(tmp_path, manifest_path="../outside.json")
    with pytest.raises(EvidenceVerificationError, match="unsafe relative path"):
        verify_bundle_manifest(bundle)

def test_presentation_entries_are_outside_source_delta(tmp_path: Path) -> None:
    before = snapshot_sources(tmp_path, fixture_registry())
    (tmp_path / ".00-research-dashboard.review-test").mkdir()
    (tmp_path / "README.md").write_text("entrypoint", encoding="utf-8")
    after = snapshot_sources(tmp_path, fixture_registry())
    assert_zero_solver_delta(before, after)
```

- [ ] **Step 2: 运行测试确认 RED**

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_sources.py -q
```

预期：缺少 `sources.py` 而失败。

- [ ] **Step 3: 实现只读 source API**

实现以下接口；下列为无函数体的签名合同：

```python
load_registry(path: Path) -> SourceRegistry
safe_source_path(results_root: Path, relative_path: str) -> Path
sha256_file(path: Path) -> str
verify_pinned_source(results_root: Path, ref: PinnedSource) -> SourceRef
verify_bundle_manifest(bundle_root: Path) -> tuple[SourceRef, ...]
snapshot_sources(results_root: Path, registry: SourceRegistry) -> SourceSnapshot
assert_zero_solver_delta(before: SourceSnapshot, after: SourceSnapshot) -> None
```

`snapshot_sources` 固定保存：六批 S0 每个 bundle manifest 以及 input/result/fields/geometry image/field image 的 hash、pinned final summary/index/convergence/atlas/parameter-map inventory、S1 campaign manifest、全部 ledger event path/hash、三个 bundle manifest/fields/input/result/mesh hash、claim/finish 计数以及 registry 白名单内 source top-level entry 列表。它明确忽略 presentation target 和本工具具名 hidden staging；不得写 source 目录。

快照时点固定为：`before` 在读取/渲染前；`after-build` 在所有 CSV/Markdown/PNG 写完但 manifest 发布前；`after-publish` 在 dashboard rename 和 root entrypoint 完成后由 verifier 重新采集。Dashboard 内保存前两者；发布后的第三份在 verification report 和仓库 publication record 中保存 hash/count 摘要。三次只比较 registry 白名单 source paths，因此允许的 staging/dashboard/README 从不进入 source mutation delta。

- [ ] **Step 4: 在真实来源上运行只读 inspect smoke test**

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python -c \
  'from pathlib import Path; from scripts.maxwell_results_dashboard.sources import load_registry, snapshot_sources; r=load_registry(Path("docs/maxwell-results-dashboard-sources.json")); s=snapshot_sources(Path("/home/guoba/projects/summer-research/maxwell-results"), r); print(s.s0_bundle_count, s.s1_claim_count, s.s1_completed_bundle_count, s.s1_interrupted_attempt_count)'
```

预期 stdout：`166 4 3 1`。

- [ ] **Step 5: 回归、静态禁令和提交**

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_models.py \
  tests/maxwell_results_dashboard/test_sources.py -q
rg -n "subprocess|notes7-modes|femwell|meep|run-next|eigensolve" \
  scripts/maxwell_results_dashboard scripts/build_maxwell_results_dashboard.py
git diff --check
git add scripts/maxwell_results_dashboard/sources.py \
  tests/maxwell_results_dashboard/conftest.py \
  tests/maxwell_results_dashboard/test_sources.py
git commit -m "feat: verify dashboard evidence sources read only"
```

预期：tests 通过；`rg` 无输出。若文档字符串需要提及物理语义，把禁令词限制在 executable source scan，而不是放宽代码调用边界。

---

## Task 3: 提取 S0 的 166 次计算并跨 campaign 合并物理案例

**Files:**

- Create: `scripts/maxwell_results_dashboard/s0.py`
- Create: `tests/maxwell_results_dashboard/test_s0.py`
- Modify: `tests/maxwell_results_dashboard/conftest.py`

- [ ] **Step 1: 写物理 identity 和 S0 状态层测试**

`canonical_s0_physics` 必须包含 dimensional model、materials、wavelength、`source.mode_band` 目标模式、source polarization、geometry family/kind 和全部物理路径参数。物理端口只保留 name/kind/role/direction/path/width/tangent；`ports[*].mode_band` 是 measurement/modal-coverage definition，不是新器件几何，必须进入 validation metadata 而不进入 physical key。还必须从 physical key 删除：

- `case_id` 和 campaign；
- `solver.resolution`、停止条件和 profile；
- boundaries PML/padding/cell size；
- monitor displacements、port monitor position/sample index；
- geometry `samples`、`sampling_density`、`geometric_tolerance_um` 和 `canonical_geometry` sampled polygons；
- sine/quintic/spline sampled body vertices；它们改由 frozen family、length、offset 和 lead/width 参数表达。

`mmi_body` 与 Y `connected_throat` 的 polygon 是实际物理几何而非任意 sampled curve：对它们删除重复闭合点和 `1e-12 µm` 内共线中间点，再在正/反方向全部 cyclic rotations 中选择 lexicographically smallest 序列，得到与起点、方向和直边加密无关的 semantic polygon signature。未知 family 或未知 polygon role 必须拒绝，不能静默丢弃。

测试必须使用真实 `b-sine-l12-o1` minimum、R10/R14/R18 和六个 sensitivity 输入，断言它们虽然 port coverage 为 band 1 与 band 1–4，仍得到同一个 `physical_case_key`；另取两个不同 DC coupling length，断言 key 不同。对 synthetic clone 改变 `samples/sampling_density`、对 straight polygon edge 加共线点，key 必须不变。完整真实来源必须得到 **75 个** physical cases；166 行每行都能定位 input/result/fields/permittivity/field image/manifest。

```python
def test_sine_campaigns_merge_to_one_physical_case(real_results_root: Path) -> None:
    rows = load_s0_records(real_results_root, real_registry())
    sine = [row for row in rows.validations if row.case_id.startswith("b-sine-l12-o1")]
    assert len({row.physical_case_key for row in sine}) == 1

def test_s0_physical_case_count_and_representation_invariance(real_results_root: Path) -> None:
    rows = load_s0_records(real_results_root, real_registry())
    assert len(rows.physical_cases) == 75
    original, resampled = representation_only_pair()
    assert canonical_s0_physics(original.input, original.index_row) == canonical_s0_physics(
        resampled.input, resampled.index_row
    )

def test_s0_inventory_is_exact(real_results_root: Path) -> None:
    rows = load_s0_records(real_results_root, real_registry())
    assert len(rows.validations) == 166
    assert sum(row.attempt_state == "completed" for row in rows.validations) == 166
    assert all(row.source_refs.fields is not None for row in rows.validations)
    assert all(row.source_refs.geometry_image is not None for row in rows.validations)
    assert all(row.source_refs.field_image is not None for row in rows.validations)

def test_s0_metric_definitions_are_not_collapsed(real_results_root: Path) -> None:
    rows = load_s0_records(real_results_root, real_registry())
    sine_r14 = [row for row in rows.validations if row.case_id == "b-sine-l12-o1" and row.resolution == 14]
    assert {row.metric_definition_id for row in sine_r14} == {
        "screening-band1", "qualified-bands1-to-4"
    }
    assert any(row.screening_purity_band1_only.to_csv() == "1" for row in sine_r14)
    assert any(row.corrected_purity.to_csv() != "not available" for row in sine_r14)
```

- [ ] **Step 2: 运行 RED tests**

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_s0.py -q
```

预期：缺少 S0 extractor 而失败。

- [ ] **Step 3: 实现 S0 extraction**

实现以下无函数体签名合同：

```python
S0_FAMILY_SLUGS = {
    "straight": "straight",
    "circular 90-degree bend": "circular-bend",
    "Euler 90-degree bend": "euler-bend",
    "sine S-bend": "sine-s-bend",
    "quintic S-bend": "quintic-s-bend",
    "predefined cubic-spline S-bend": "spline-s-bend",
    "directional coupler": "directional-coupler",
    "MMI": "mmi",
    "symmetric Y-junction": "y-junction",
}

canonical_polygon_vertices(vertices: Sequence[Sequence[float]]) -> tuple[tuple[float, float], ...]
canonical_s0_physics(input_record: Mapping[str, object], index_row: Mapping[str, str]) -> Mapping[str, object]
load_s0_records(results_root: Path, registry: SourceRegistry) -> StageDataset
aggregate_s0_qualification(rows: Sequence[ValidationRecord], convergence_rows: Sequence[Mapping[str, str]]) -> Qualification
```

每个 `results-index.csv` row 以其 `result_directory` 为 bundle root，但必须验证该目录 resolve 后位于 registry 声明的 campaign 内。Family-specific extractor 的封闭规则为：straight/circular/Euler/DC 使用去掉 representation fields 后的 high-level paths；sine/quintic/spline 使用 index 的 family/length/offset 加 lead/width；MMI 使用 normalized `mmi_body` polygon 加 leads；Y 使用 high-level branches、normalized `connected_throat` 和 leads。数值 metric 首选 frozen `results-index.csv`；三网格资格状态和 failure reason 由 pinned `convergence-summary.csv` 投影；原 `result.json` 用于补充表格但不得覆盖 frozen summary 的不同定义。

Metric projection 必须同时保存 configured port modal bands、`metric_definition_id`、power-closure/IL/purity definition、screening band-1 purity、corrected bands-1–4 purity 和 higher-order propagating fraction。Minimum campaign 使用 `screening-band1`；convergence/refinement/sensitivity 使用 `qualified-bands1-to-4`。跨定义不得做数值合并、漂移或排名。

资格聚合规则：存在 formal `overall_passed=true` 时为 `qualified`；存在 formal row 且 `overall_passed=false` 时为 `not-qualified`；只有 screening evidence 时为 `not-applicable`；sensitivity variant 继承 base physical case 的资格结论，但 validation row 继续保存 source 的 `not applicable (sensitivity variant)`。S0 stage state 为 `complete`，stage decision 为 `not available`，结论逐字引用 final summary 的有边界结论，不制造新 decision schema。

- [ ] **Step 4: 运行真实数据 checks**

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_s0.py -q
```

预期：166 validations、75 physical cases、九个 family slug；`b-sine-l12-o1` 跨三批合并；DC/MMI/Y formal failures 保持 not-qualified；S0 bundle status 不因聚合被改写；同一 sine 的 screening 与 qualification IL/purity 保留不同 definition ID。

- [ ] **Step 5: 提交**

```bash
git diff --check
git add scripts/maxwell_results_dashboard/s0.py \
  tests/maxwell_results_dashboard/conftest.py \
  tests/maxwell_results_dashboard/test_s0.py
git commit -m "feat: normalize archived S0 device evidence"
```

---

## Task 4: 提取 S1 三个 bundle 和一个 interrupted attempt

**Files:**

- Create: `scripts/maxwell_results_dashboard/s1.py`
- Create: `tests/maxwell_results_dashboard/test_s1.py`
- Modify: `tests/maxwell_results_dashboard/conftest.py`

- [ ] **Step 1: 写失败的 S1 证据测试**

测试真实 campaign 的四个 invocation，要求：

- `m1-coarse`、`m1-medium`、`m1-fine` attempt=`completed`、bundle=`accepted`；
- `d6-fine` attempt=`interrupted`、bundle source status=`failed`、无 fields/image；
- 三个 bundle 各 8 个 mode，每 mode 六个 complex128 `161×161` 分量，全部 finite；
- x/y 各 161 点且单位按 producer 定义为 µm；场数组权威轴序固定为 `shape=(len(y_um),len(x_um))`、`axis0=y`、`axis1=x`；
- design qualification、stage state/conclusion、field overlap 和 mode identity 都是 `pending`；
- device T/R/IL/S/unitarity 是 `not applicable`；
- extractor 不进行 overlap、mode assignment 或 raw-index 重排。

```python
def test_s1_current_state_is_three_complete_one_interrupted(real_results_root: Path) -> None:
    stage = load_s1_records(real_results_root, real_registry())
    assert [v.validation_id for v in stage.validations] == [
        "m1-coarse", "m1-medium", "m1-fine", "d6-fine"
    ]
    assert [v.attempt_state for v in stage.validations] == [
        "completed", "completed", "completed", "interrupted"
    ]
    assert stage.physical_cases[0].design_qualification == "pending"
    assert stage.stage.stage_decision == "pending"

def test_s1_fields_are_complete_but_untracked(real_results_root: Path) -> None:
    stage = load_s1_records(real_results_root, real_registry())
    for bundle in stage.complete_bundles:
        assert len(bundle.raw_modes) == 8
        assert bundle.mode_identity == "producer raw index; identity pending"
        assert bundle.field_axis_order == ("y", "x")
        assert bundle.field_overlap.to_csv() == "pending"
        assert all(component.shape == (161, 161) for mode in bundle.raw_modes for component in mode.fields.values())
```

- [ ] **Step 2: 运行 RED tests**

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_s1.py -q
```

- [ ] **Step 3: 实现 ledger/bundle/raw-field extraction**

实现以下无函数体签名合同：

```python
load_s1_attempts(campaign_root: Path) -> tuple[S1Attempt, ...]
load_s1_bundle(bundle_root: Path, expected_components: tuple[str, ...]) -> S1Bundle
load_s1_records(results_root: Path, registry: SourceRegistry) -> StageDataset
```

尝试顺序只能来自 claim `ordinal`；finish 必须通过 `claim_event_ref` 匹配；published bundle 必须由 finish event 的 hash-bound ref 定位并再次验证 manifest。`fields.npz` 用 `allow_pickle=False` 打开。Loader 必须验证每个场数组 `shape == (len(y_um),len(x_um))` 并保存 axis-order metadata；禁止因为当前网格是 `161×161` 而猜测或转置。Mode scalar 只逐字投影 `result.json` 的 `mode_index`、bound、complex `n_eff`、beta、Aeff、confinement、TE fraction、residual、power_w 和 power_error。

S1 geometry identity 包含 `rectangular width=0.66 um,height=0.30 um`、`n_core=2.0,n_cladding=1.44`、`lambda=1.55 um`、full-vector eigenproblem；mesh/domain/order/field-grid points 排除在 physical key 外，进入 validation columns。其 `metric_definition_id="s1-cross-section-eigenmode"`，configured modal bands 和所有有限器件 IL/purity/closure definitions 为 `not applicable`。

- [ ] **Step 4: 运行 S1 tests 和 source regression**

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_sources.py \
  tests/maxwell_results_dashboard/test_s1.py -q
```

预期：3 accepted bundles、1 interrupted attempt、24 个 raw mode records；没有 analysis/track/overlap 输出。

- [ ] **Step 5: 提交**

```bash
git diff --check
git add scripts/maxwell_results_dashboard/s1.py \
  tests/maxwell_results_dashboard/conftest.py \
  tests/maxwell_results_dashboard/test_s1.py
git commit -m "feat: project current S1 anchor evidence"
```

---

## Task 5: 从现有 S1 raw fields 离线生成必要图片

**Files:**

- Create: `scripts/maxwell_results_dashboard/plots.py`
- Create: `tests/maxwell_results_dashboard/test_plots.py`

- [ ] **Step 1: 写 plot contract tests**

每个 complete bundle 固定生成三张图：

1. `{validation_id}-geometry-mesh.png`：实际 domain、rectangle core boundary 和 `mesh.msh` triangles；
2. `{validation_id}-raw-mode-0-components.png`：producer raw mode 0 的 `|E|²`、`|Ex|`、`|Ey|`、`|Ez|` 四 panel；
3. `{validation_id}-producer-bound-modes.png`：该 bundle 中所有 producer `bound=true` raw modes 的 `|E|²`，每 panel 标 raw index 和 `identity pending`。

阶段层另生成：

4. `raw-mode-0-intensity-comparison.png`：coarse/medium/fine 的 raw index 0 `|E|²`，固定 `[-2,2]×[-2,2] µm`、相同方向/aspect/common `vmax`；
5. `raw-mode-0-metrics-vs-validation.png`：按 validation 显示 raw index 0 的 `Re(n_eff)`、Aeff、confinement、TE fraction；图标题明确 `raw index only — no mode tracking`。

三 bundle 因而生成 11 张 PNG。测试读取 PNG 验证非空、尺寸合理、三 bundle panel color limit metadata 相同，并断言 interrupted attempt 没有图片。

```python
def test_s1_plot_inventory_is_exact(s1_stage: StageDataset, tmp_path: Path) -> None:
    inventory = render_s1_plots(s1_stage, tmp_path)
    assert len(inventory) == 11
    assert all(item.path.stat().st_size > 10_000 for item in inventory)
    assert not any("d6-fine" in item.path.name for item in inventory)
    assert all(item.solver_invocations == 0 for item in inventory)

def test_field_axes_are_y_then_x_without_transpose(tmp_path: Path) -> None:
    bundle = asymmetric_field_bundle(x_points=5, y_points=3, peak_yx=(1, 4))
    plot = render_mode_components(bundle, raw_mode_index=0, output=tmp_path / "axes.png")
    assert plot.axis_order == ("y", "x")
    assert plot.peak_xy == (bundle.x_um[4], bundle.y_um[1])
    assert plot.geometry_width_axis == "x"
    assert plot.geometry_height_axis == "y"
```

- [ ] **Step 2: 运行 RED tests**

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_plots.py -q
```

- [ ] **Step 3: 实现固定绘图语义**

实现 `electric_intensity` 的 exact 公式和其余无函数体签名合同：

```python
def electric_intensity(fields: Mapping[str, np.ndarray]) -> np.ndarray:
    return np.abs(fields["Ex"]) ** 2 + np.abs(fields["Ey"]) ** 2 + np.abs(fields["Ez"]) ** 2

render_geometry_mesh(bundle: S1Bundle, output: Path) -> PlotRef
render_mode_components(bundle: S1Bundle, raw_mode_index: int, output: Path) -> PlotRef
render_bound_mode_atlas(bundle: S1Bundle, output: Path) -> PlotRef
render_s1_plots(stage: StageDataset, output_dir: Path) -> tuple[PlotRef, ...]
```

所有图使用 x/y µm、origin lower、equal aspect、非负 sequential colormap。对任意场数组 `A[y_index,x_index]`，固定调用语义是 `imshow(A, origin="lower", extent=[x_min,x_max,y_min,y_max])`，不得转置；rectangle 的 `0.66 µm` width 沿 x、`0.30 µm` height 沿 y。四分量 panel 使用 bundle 内共同 window，并在 caption metadata 保存 normalization=`producer power-normalized sampled fields`、quantity、units、raw mode index、bundle fingerprint、fields SHA-256、axis order、common/independent color scale。Geometry/mesh 用 meshio 读取现有 `.msh`，只绘制二维 triangle edges，不重建 mesh。

Raw mode 0 跨 validation 比较采用共同 `vmax=max(all three intensity arrays)`。图和 metadata 必须同时写 `raw-index trend only; no tracking; not a convergence determination`。各 bundle 的 components 图若不同量纲/幅值分别缩放，必须在图和 metadata 明写 `independent color scales; do not compare panel brightness`。

- [ ] **Step 4: 运行 plot tests 并人工检查两张真实图**

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_plots.py -q
```

使用本地图片查看器检查 `m1-fine-geometry-mesh.png` 和 `raw-mode-0-intensity-comparison.png`：坐标方向、矩形位置、网格、色条、标题、单位和 identity-pending 标记必须可读。

- [ ] **Step 5: 提交**

```bash
git diff --check
git add scripts/maxwell_results_dashboard/plots.py \
  tests/maxwell_results_dashboard/test_plots.py
git commit -m "feat: render S1 fields without solving"
```

---

## Task 6: 生成阶段、几何族、案例页面和结构化表格

**Files:**

- Create: `scripts/maxwell_results_dashboard/render.py`
- Create: `tests/maxwell_results_dashboard/test_render.py`

- [ ] **Step 1: 写 dashboard tree tests**

测试必须证明：

- 根 dashboard 同时有 S0、S1 两行 stage summary；
- S0 在 `all-validations.csv` 恰有 166 行，S1 恰有 4 行；
- S0 有九个 family 页面，每个跨 campaign 去重 physical case 有一个案例页；
- `physical-cases.csv` 中 S0 恰有 75 行；同一案例的 screening-band1 与 qualified-bands1-to-4 指标按 definition/campaign 分组，不出现跨定义聚合值；
- 每个 S0 completed validation 页面块同时嵌入 geometry 和 `|Ez|`，总计各 166 个有效引用；
- 每个 S1 complete validation 页面块有 geometry/mesh、components 和 producer-bound atlas；interrupted d6 明写 unavailable；
- S0/S1 方程、场语义、loss 和 unitarity 边界准确；
- `not available`、`not applicable`、`pending` 不被空字符串或 0 替换；
- `physical-cases.csv` 不按 bundle fingerprint 拆分同一 sine case。

```python
def test_rendered_validation_counts(dashboard_root: Path) -> None:
    rows = list(csv.DictReader((dashboard_root / "all-validations.csv").open()))
    assert sum(row["stage_id"] == "S0-completed-2d" for row in rows) == 166
    assert sum(row["stage_id"] == "S1-cross-sections" for row in rows) == 4

def test_every_s0_bundle_has_two_embedded_images(dashboard_root: Path) -> None:
    rows = s0_validation_rows(dashboard_root)
    assert sum(row["geometry_image_path"].endswith("permittivity.png") for row in rows) == 166
    assert sum(row["field_primary_image_path"].endswith("field_ez_magnitude.png") for row in rows) == 166
```

- [ ] **Step 2: 运行 RED tests**

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_render.py -q
```

- [ ] **Step 3: 实现 renderer**

实现以下无函数体签名合同：

```python
render_dashboard(
    results_root: Path,
    output_root: Path,
    s0: StageDataset,
    s1: StageDataset,
    plots: Sequence[PlotRef],
    before_snapshot: SourceSnapshot,
) -> RenderInventory
```

页面内容固定为：

- `root-entrypoint.md`：由 renderer 同时生成的 publication payload，不是 dashboard 内普通浏览页；exact bytes 以最终 `/home/guoba/projects/summer-research/maxwell-results/README.md` 所在目录为链接解析基准，主链接固定为 `00-research-dashboard/README-zh.md`，CSV 链接固定带 `00-research-dashboard/` 前缀。Verifier 不按其 staging 存储位置扫描链接，而是先投影到 results-root README 位置再验证；发布后的根 README 必须与 payload byte-for-byte 相同；
- 根 `README-zh.md`：两阶段的“几何族 × 物理参数案例 × 验证/attempt = invocations”表、可信结论、pending/negative 结论、入口链接和状态图例；
- S0 stage 页：2D scalar driven Maxwell 条件、166 次分解表、九几何族表、qualified/not-qualified 边界、现有 field atlas/parameter maps 链接；
- S0 family 页：公共物理条件、参数轴表、案例列表、qualification 和 performance columns；
- S0 case 页：公共物理/几何/数值三表、四层状态、每个 validation 的 permittivity+`|Ez|` 图片板、T/R/residual/IL/purity/phase/适用 splitter metrics、raw evidence links；性能表先按 `metric_definition_id` 和 campaign 分栏，每栏醒目标出 configured bands、IL/purity/closure definition，禁止跨栏排行或 drift；
- S1 stage/case 页：full-vector eigenproblem 条件、rectangle 参数、4 attempt 状态、每个 raw mode 的 mode table、三 bundle 图片、d6 中断说明、T/R/IL/S/unitarity=`not applicable`、identity/overlap/convergence=`pending`；
- historical page：列出历史 `wp08*`/`wp09*` 顶层目录，标为背景/非当前权威，不复制原件。

所有源证据链接通过 `os.path.relpath(source, page.parent)` 生成，禁止 `file://`。真实 build 的 hidden staging 与最终 dashboard 是同一 results-root 下的 sibling 且目录深度相同，因此原子 rename 前后 relative links 字节不变。测试必须用一个已知 sine source 证明 staging link 和发布后 link 都 resolve 到同一 source。CSV 的 JSON cell 使用 canonical compact JSON。Markdown 图片 caption 必须包含字段语义、单位、validation、source bundle 和 scale policy。

- [ ] **Step 4: 运行 render tests**

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_models.py \
  tests/maxwell_results_dashboard/test_s0.py \
  tests/maxwell_results_dashboard/test_s1.py \
  tests/maxwell_results_dashboard/test_plots.py \
  tests/maxwell_results_dashboard/test_render.py -q
```

- [ ] **Step 5: 提交**

```bash
git diff --check
git add scripts/maxwell_results_dashboard/render.py \
  tests/maxwell_results_dashboard/test_render.py
git commit -m "feat: build Maxwell results dashboard pages"
```

---

## Task 7: 完整 verifier、安全 publisher 和 CLI

**Files:**

- Create: `scripts/maxwell_results_dashboard/verify.py`
- Create: `scripts/maxwell_results_dashboard/cli.py`
- Create: `scripts/build_maxwell_results_dashboard.py`
- Create: `tests/maxwell_results_dashboard/test_verify.py`
- Create: `tests/maxwell_results_dashboard/test_cli.py`

- [ ] **Step 1: 写 verifier/publisher 的失败测试**

Verifier 必须拒绝：

- duplicate physical/invocation key；
- S0 行数不是 166、S0 physical cases 不是 75、S1 不是 4/3/1；
- 任一 source hash、Markdown link 或 PNG 缺失；
- S1 interrupted row 含 field image；
- S1 device metric 为数值；
- S1 track/overlap/principal identity 被填值；
- S1 anchor convergence、physical qualification 或 stage conclusion 被写成 converged/qualified/accepted；
- `raw-mode-0-metrics-vs-validation` 的 title/caption 缺少 `raw-index trend only`、`no tracking` 或 `not a convergence determination` 任一声明；
- bundle accepted 被错误提升为 design qualified；
- S0 metric definition/modal coverage 缺失，screening purity 被填进 corrected purity，或任何表/图跨 definition ID 聚合、排名或 drift；
- 任一 CSV evidence/case/image path 不是 logical results-root-relative POSIX path，或 source resolve/final internal resolve/staging internal projection 后逃出各自允许 root；
- 166 个 S0 input/result/fields/permittivity/field image/manifest 中任一不存在或 hash 与 source manifest 不符；
- source before/after snapshot 有新增/改变；
- output manifest 自身外的文件未被 inventory；
- staging 的已知 S0 relative link 在 final-path projection 下不能 resolve 到同一 source；
- `root-entrypoint.md` 未被 manifest inventory，或 root README bytes 与它不一致；
- `root-entrypoint.md` 未按 results-root README 基准解析，或其投影链接断开；
- publisher 遇到内容不匹配的目标目录或 results-root `README.md`。

```python
def test_verifier_rejects_s1_device_loss(dashboard_root: Path) -> None:
    rewrite_validation_cell(dashboard_root, "d6-fine", "insertion_loss_db", "0")
    with pytest.raises(DashboardVerificationError, match="S1 insertion loss must be not applicable"):
        verify_dashboard(dashboard_root)

def test_verifier_rejects_claimed_s1_convergence(dashboard_root: Path) -> None:
    rewrite_s1_stage_field(dashboard_root, "anchor_convergence", "converged")
    with pytest.raises(DashboardVerificationError, match="S1 convergence must remain pending"):
        verify_dashboard(dashboard_root)

def test_verifier_rejects_cross_definition_loss_summary(dashboard_root: Path) -> None:
    add_cross_definition_rank(dashboard_root, physical_case="b-sine-l12-o1")
    with pytest.raises(DashboardVerificationError, match="metric definitions must not be aggregated"):
        verify_dashboard(dashboard_root)

def test_csv_paths_resolve_from_results_root(dashboard_root: Path, results_root: Path) -> None:
    report = verify_dashboard(dashboard_root, results_root)
    assert report.s0_input_links == 166
    assert report.s0_result_links == 166
    assert report.s0_raw_field_links == 166
    assert report.s0_geometry_image_links == 166
    assert report.s0_field_image_links == 166
    assert report.s0_manifest_links == 166

def test_internal_csv_paths_project_to_staging_then_final(staging_root: Path, results_root: Path) -> None:
    logical_paths = {
        "field_components_image_path": "00-research-dashboard/S1-cross-sections/geometries/rectangle-anchor/images/m1-fine-raw-mode-0-components.png",
        "case_page": "00-research-dashboard/S1-cross-sections/geometries/rectangle-anchor/cases/pc-anchor/README-zh.md",
    }
    final_root = results_root / "00-research-dashboard"
    for logical in logical_paths.values():
        suffix = PurePosixPath(logical).relative_to("00-research-dashboard")
        staging_path = resolve_csv_path(logical, results_root, staging_root)
        final_path = resolve_csv_path(logical, results_root, final_root)
        assert staging_path == staging_root / suffix
        assert final_path == results_root / logical
        assert sha256_file(staging_path) == sha256_file(final_path)

def test_publisher_never_overwrites_mismatched_target(tmp_path: Path) -> None:
    target = tmp_path / "00-research-dashboard"
    target.mkdir()
    with pytest.raises(FileExistsError):
        publish_dashboard(verified_staging(tmp_path), tmp_path)

def test_publisher_recovers_missing_root_readme(tmp_path: Path) -> None:
    staging = verified_staging(tmp_path)
    simulate_dashboard_rename_before_readme(staging, tmp_path)
    published = publish_dashboard(staging, tmp_path)
    assert published.root_readme_recovered is True
    assert (tmp_path / "README.md").read_bytes() == (
        tmp_path / "00-research-dashboard" / "root-entrypoint.md"
    ).read_bytes()

def test_root_entrypoint_links_use_results_root_base(tmp_path: Path) -> None:
    dashboard = rendered_dashboard(tmp_path)
    payload = dashboard / "root-entrypoint.md"
    assert resolve_payload_link(payload, "00-research-dashboard/README-zh.md") == (
        tmp_path / "00-research-dashboard" / "README-zh.md"
    )
```

- [ ] **Step 2: 运行 RED tests**

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard/test_verify.py \
  tests/maxwell_results_dashboard/test_cli.py -q
```

- [ ] **Step 3: 实现 verifier、manifest 和 publisher**

实现以下无函数体签名合同：

```python
verify_dashboard(dashboard_root: Path, results_root: Path) -> VerificationReport
write_dashboard_manifest(dashboard_root: Path, report: VerificationReport) -> Path
publish_dashboard(verified_staging: Path, results_root: Path) -> PublishedDashboard
main(argv: Sequence[str] | None = None) -> int
```

`dashboard-manifest.json` inventory 包含除自身外每个 dashboard file 的 relative path、bytes、SHA-256；另外保存 source registry ref、before/after-build snapshot refs、counts、plot semantics、`solver_invocations=0`、generation UTC、tool Git commit、`root-entrypoint.md` hash 和由这些稳定字段计算的 `publication_intent_id`。Verifier 写 manifest 后再进行第二遍全量校验。

Publisher 流程固定为：

1. hidden staging 在 results-root 内完成 build/verify；
2. 确认 final target 和 root README 均不存在，或只进入下述 exact-content 恢复分支；
3. 逐文件重验 bytes/hash，并 fsync files/directories；
4. 同文件系统 `os.replace` hidden staging 为 `00-research-dashboard`；
5. 从已发布 dashboard 内 hash-verified `root-entrypoint.md` 读取 exact bytes，以临时 sibling + `os.replace` 发布 root `README.md`；
6. 再运行 published-tree verifier；
7. rename 前失败保留具名 staging/quarantine，不删除 source；
8. crash 恢复只允许三种状态：两个目标都不存在时正常发布；dashboard 已存在、其 manifest/`publication_intent_id`/source refs 全部有效且 README 缺失时，只从其 `root-entrypoint.md` 补 README；两个目标都存在且 README hash 等于 `root-entrypoint.md` 时幂等 verify。任何不匹配或“README 存在但 dashboard 缺失”的状态都拒绝。恢复时允许 CLI 指定的 former staging path 已因成功 rename 而不存在。

CLI 子命令固定为：

```text
inspect --results-root --sources
build --results-root --sources --staging-root
verify --results-root --dashboard-root
preserve-staging --results-root --dashboard-root
publish --results-root --sources --dashboard-root
```

`inspect` 除 source counts 外必须只读分类 `fresh|recover-readme|already-published|conflict` publication state。`preserve-staging` 只接受 results-root 内、名称精确以 `.00-research-dashboard.review-` 开头且含本工具 marker 的目录；将其原子重命名为带 compact UTC 和 UUID4 的 immutable `superseded` 名称，碰撞即拒绝，不删除文件。`publish` 在 stdout 输出 published dashboard、manifest SHA-256、S0/S1 counts 和 solver invocation delta。CLI 不提供 solve/retry/resume 参数。

- [ ] **Step 4: 运行全部 dashboard tests 和静态检查**

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard -q
/home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m compileall -q scripts/maxwell_results_dashboard scripts/build_maxwell_results_dashboard.py
rg -n "subprocess|notes7-modes|femwell|meep|run-next|eigensolve" \
  scripts/maxwell_results_dashboard scripts/build_maxwell_results_dashboard.py
git diff --check
```

预期：tests/compileall 通过；禁令 scan 无输出。

- [ ] **Step 5: 提交**

```bash
git add scripts/maxwell_results_dashboard/verify.py \
  scripts/maxwell_results_dashboard/cli.py \
  scripts/build_maxwell_results_dashboard.py \
  tests/maxwell_results_dashboard/test_verify.py \
  tests/maxwell_results_dashboard/test_cli.py
git commit -m "feat: verify and publish Maxwell results dashboard"
```

---

## Task 8: 用真实数据在同文件系统 staging 中零求解构建、视觉复核并发布

**Files:**

- Create after successful publication: `docs/maxwell-results-dashboard-publication.json`
- Create outside repo: `/home/guoba/projects/summer-research/maxwell-results/README.md`
- Create outside repo: `/home/guoba/projects/summer-research/maxwell-results/00-research-dashboard/`

- [ ] **Step 1: 发布前只读 preflight**

```bash
git status --short
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  scripts/build_maxwell_results_dashboard.py inspect \
  --results-root /home/guoba/projects/summer-research/maxwell-results \
  --sources docs/maxwell-results-dashboard-sources.json
```

`inspect` 必须先输出 publication state 四值之一：

| State | Dashboard | Root README | 动作 |
|---|---|---|---|
| `fresh` | absent | absent | 继续 Step 2–6 |
| `recover-readme` | manifest/intent valid | absent | 跳过 Step 2–5，直接 Step 6 补入口 |
| `already-published` | manifest/intent valid | bytes 等于 payload | 跳过 Step 2–6，直接 Step 7 幂等复核 |
| `conflict` | 其他任意组合 | 其他任意组合 | 停止并报告，不写入 |

正常首次执行预期 `fresh`。其余 inspect 内容：S0 `166` bundles、`75` physical cases、`166` fields/permittivity；S1 `4` claims、`3` complete bundles、`1` interrupted、`24` raw modes；source pins 全部有效；solver delta `0`。因此 rename 后 crash 不会被“必须全不存在”的 preflight 挡住。

- [ ] **Step 2: 仅在 publication state=`fresh` 时，在 results-root 的 hidden sibling 完整 build 和 verify，不发布**

先确认固定 review staging 不存在：

```bash
test ! -e /home/guoba/projects/summer-research/maxwell-results/.00-research-dashboard.review-20260824
```

然后 build：

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  scripts/build_maxwell_results_dashboard.py build \
  --results-root /home/guoba/projects/summer-research/maxwell-results \
  --sources docs/maxwell-results-dashboard-sources.json \
  --staging-root /home/guoba/projects/summer-research/maxwell-results/.00-research-dashboard.review-20260824
```

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  scripts/build_maxwell_results_dashboard.py verify \
  --results-root /home/guoba/projects/summer-research/maxwell-results \
  --dashboard-root /home/guoba/projects/summer-research/maxwell-results/.00-research-dashboard.review-20260824
```

若固定路径已存在则停止并报告，不删除、不覆盖、不用 glob 猜测其他目录。

- [ ] **Step 3: 视觉复核代表页面和图片**

至少检查：

- S0 sine、quintic、DC、MMI、Y 各一个案例页；
- 每页 geometry/permittivity 与对应 `|Ez|` 成对且 validation 标签正确；
- S1 `m1-fine-geometry-mesh.png`、`m1-fine-raw-mode-0-components.png`、`raw-mode-0-intensity-comparison.png`；
- 色条、坐标、µm 单位、raw index、identity pending、independent/common scale 警告可读；
- d6-fine 显示 interrupted/failed source status/fields unavailable，而非空白图。

发现纯展示错误只修改 renderer/plotter 并重跑 tests/build；不得调用 solver，也不得改变 source bundle status。

- [ ] **Step 4: 在发布前请求独立 code/data review**

使用 `superpowers:requesting-code-review`，给 reviewer：设计 spec、本文、source registry、Task 1–7 commits、完整 tests 输出、verified staging tree/manifest 和零求解 before/after snapshots。Reviewer 必须优先检查：

1. source-only、无 solve path；
2. 同一物理案例跨 campaign 合并正确；
3. 四层状态没有串层；
4. S0 field/loss 语义与 raw evidence 一致；
5. S1 raw index/pending/not-applicable 没有被夸大；
6. 166+4 invocation accounting；
7. 图片数量、caption、scale 和链接；
8. staging build 没有触碰原始结果。

- [ ] **Step 5: 核验 review 并重新验证 staging**

收到 review 后使用 `superpowers:receiving-code-review` 核验每条意见。只修复有证据支持的代码/展示问题。若需要重建，先运行 `preserve-staging`，让工具把旧 staging 原子重命名为带 compact UTC 与 UUID4 的唯一 immutable superseded 路径；然后重新运行 Task 7 全部 tests、Task 8 Step 2 build/verify 和 Step 3 visual QA。不得删除 source 或已发布结果。

需要重建时的 exact 命令为：

```bash
PYTHONPATH=. /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  scripts/build_maxwell_results_dashboard.py preserve-staging \
  --results-root /home/guoba/projects/summer-research/maxwell-results \
  --dashboard-root /home/guoba/projects/summer-research/maxwell-results/.00-research-dashboard.review-20260824
```

- [ ] **Step 6: 执行安全发布或 `recover-readme` 恢复**

该命令需要对 results root 的新增写权限，但只允许新建两个固定目标：

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  scripts/build_maxwell_results_dashboard.py publish \
  --results-root /home/guoba/projects/summer-research/maxwell-results \
  --sources docs/maxwell-results-dashboard-sources.json \
  --dashboard-root /home/guoba/projects/summer-research/maxwell-results/.00-research-dashboard.review-20260824
```

在 `fresh` 分支，`--dashboard-root` 必须存在并是刚刚 reviewed staging；在 `recover-readme` 分支，允许该 former staging path 因成功 rename 而不存在，publisher 改为验证 final dashboard 的 intent/payload 后只补根 README。预期：发布或恢复 `00-research-dashboard` 和根 README；不改写其他 source top-level entry；reported solver invocation delta=`0`。

- [ ] **Step 7: 发布后完整验证**

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  scripts/build_maxwell_results_dashboard.py verify \
  --results-root /home/guoba/projects/summer-research/maxwell-results \
  --dashboard-root /home/guoba/projects/summer-research/maxwell-results/00-research-dashboard
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard -q
```

必须得到：

- S0 validation rows=`166`、physical cases=`75`；S0 input/result/raw-field/geometry-image/field-image/manifest links 均=`166/166`；
- S0 metric-definition/coverage 缺失=`0`、cross-definition aggregates=`0`；
- S1 attempts=`4`、complete bundles=`3`、interrupted=`1`、raw modes=`24`；
- S1 generated plots=`11`；
- duplicate keys=`0`、broken links=`0`、hash failures=`0`；
- before/after source mutation=`0`、new ledger events=`0`、new solver claims=`0`；
- after-publish fresh source-scoped snapshot 与 embedded before/after-build source snapshots 一致；
- S1 qualification/conclusion/identity/overlap/anchor convergence=`pending`；
- solver invocations during dashboard work=`0`。

- [ ] **Step 8: 写 publication record 并提交**

`docs/maxwell-results-dashboard-publication.json` 固定包含：published absolute path、dashboard manifest relative path/bytes/SHA-256、source registry SHA-256、implementation commit、published UTC、S0/S1 counts、generated plot count、broken-link/hash-failure/source-mutation counts、after-publish fresh source snapshot digest 和 `solver_invocations=0`。

```bash
git diff --check
git add docs/maxwell-results-dashboard-publication.json
git commit -m "docs: record Maxwell dashboard publication"
git status --short
```

预期：implementation worktree clean；commander worktree 的原有 dirty/untracked 状态未改变。

---

## Task 9: 发布后独立审计与交付

**Files:**

- Verify only: all Task 1–8 files and published dashboard

- [ ] **Step 1: 请求独立 published-artifact audit**

由未参与实现的 reviewer 对 published tree 做只读审计，输入为：设计 spec、本文、source registry、Task commits、完整 tests 输出、published manifest 和零求解 before/after snapshots。Reviewer 复核：

1. source-only、无 solve path；
2. 同一物理案例跨 campaign 合并正确；
3. 四层状态没有串层；
4. S0 field/loss 语义与 raw evidence 一致；
5. S1 raw index/pending/not-applicable 没有被夸大；
6. 166+4 invocation accounting；
7. 图片数量、caption、scale 和链接；
8. publication 没有触碰原始结果；
9. published tree 与发布前 reviewed staging 的 manifest payload 一致。

- [ ] **Step 2: 处理审计结果**

审计 clean 才进入最终交付。若审计发现 blocker/major，不覆盖 fixed target、不静默修补；保留证据并向 commander 报告，需要新的 versioned companion publication 决策。任何审计意见都不能授权新求解。

- [ ] **Step 3: 最终 verification-before-completion**

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/maxwell-dashboard-mplconfig PYTHONPATH=. \
  /home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m pytest tests/maxwell_results_dashboard -q
/home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python \
  -m compileall -q scripts/maxwell_results_dashboard scripts/build_maxwell_results_dashboard.py
git diff --check
git status --short
```

然后再次运行 published dashboard verifier，并报告 exact test counts、dashboard manifest SHA-256、S0/S1 counts、S1 plot count、broken links、source mutations 和 solver invocation delta。没有这些新鲜证据不得声称完成。

---

## Spec traceability

| Design requirement | Implementation task |
|---|---|
| 原结果不动、只建展示层 | Global Constraints、Tasks 2/7/8 |
| 阶段→几何→案例→验证 | Tasks 3/4/6 |
| physical/invocation 双 key | Tasks 1/3/4 |
| 四层状态分离 | Tasks 1/3/4/6/7 |
| S0 166 个 bundle 逐例图片 | Tasks 3/6/7/8 |
| S1 从 raw fields 画图、零 eigensolve | Tasks 4/5/7/8 |
| S1 identity/overlap/conclusion pending | Tasks 4/5/6/7 |
| loss/power closure/unitarity 边界 | Tasks 3/4/6/7 |
| 表格、图片、source refs 和 hash | Tasks 5/6/7/8 |
| 未来 S2–S9 必要图合同 | Global Constraints；引用 design spec §8 |

## Plan self-review checklist

- [x] 每个设计 requirement 已映射到至少一个 Task。
- [x] 每个实现 Task 都先有 failing test，再有最小实现、focused verification 和 commit。
- [x] 所有路径、source hashes、S0/S1 counts、输出 schema 和图片 inventory 已具体化。
- [x] 数据类型统一：一次 invocation 一行；S1 modes 在附表展开；缺失状态不用 null/0 混淆。
- [x] 没有把 S1 accepted bundle 提升为 complete anchor 或 qualified case。
- [x] 没有把 S0 residual 称为 full unitarity 或 radiation loss。
- [x] 没有 solver/runner/subprocess 调用路径。
- [x] 没有移动、删除、覆盖 source results 的步骤。
- [x] 执行前用以下命令确认本文没有遗留 implementation placeholders：

```bash
rg -n "T[O]DO|T[B]D|F[I]XME|X[X]X|implement[ ]later|add[ ]tests[ ]later" \
  docs/superpowers/plans/2026-08-24-maxwell-results-dashboard-implementation-plan.md
```

预期：无输出。
