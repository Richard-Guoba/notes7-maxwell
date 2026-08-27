# S1 全矢量截面稳定性研究实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不修改稳定 Maxwell/FEM 求解器的前提下，建立并执行一个最多 34 次 eigensolve 的 S1 研究，可靠比较七种等名义高折射率面积截面的全矢量本征模式。

**Architecture:** 从稳定提交 `ae5606ad4bdc2be508ae649107e0a501627cafa8` 建立隔离实施工作树；新增内容仅限 S1 case、campaign orchestration、只读 bundle 审计、模式匹配、门槛判定、测试和报告。每个数值配置都独立调用冻结的 `bin/notes7-modes solve`，先写到独立 attempt staging，完整校验后才原子发布到永久 bundle 目录；当前规划工作树和旧 1C 证据始终只读。

**Tech Stack:** Python 3.12、FEMWELL 0.1.12、scikit-fem 12.0.2、NumPy 2.5.2、SciPy 1.18.0、Shapely 2.1.2、pytest、JSON/CSV/NPZ、Git worktree。

**Spec:** `docs/superpowers/specs/2026-08-22-maxwell-progressive-stability-research-design.md`

## Global Constraints

- 本计划的编写和批准不授权 eigensolve；Task 11 和之后必须取得新的、明确写出次数上限的用户授权，并放到独立执行窗口。
- 稳定 solver baseline 必须为 `ae5606ad4bdc2be508ae649107e0a501627cafa8`；当前规划工作树 `feature/maxwell-solver` 不是运行来源。
- 不修改 `bin/notes7-modes`、`experiments/maxwell_modes`、shared FEM、schema、geometry backend、normalization、`maxwell_solver` 或 `maxwell_device`。
- S1 仅研究 lossless、isotropic、nondispersive 材料；`lambda=1.55 um`、`n_core=2.0`、`n_cladding=1.44`。
- 七个截面均请求 8 个全矢量模式；不能把它们等同于后续 2D scalar `Ez` driven-device 解。
- 固定计划 30 次，最多 2 次自适应数值等级，最多 2 次完全相同输入重试，solver invocation 硬上限 34。
- Rectangle anchor 的四个不同配置必须最先运行；为严格满足“四次后停止”，anchor 阶段不使用重试。
- 只有 bundle 缺失或不完整的 main/adaptive 输入可以完全相同地重试一次；全阶段最多两次，重试也计入 34。
- 不使用内置 `notes7-modes converge`：它只改变 core mesh，不能实现 S1 的 core/cladding 成对网格和多指标模式跟踪。
- 所有旧结果和新 bundle 均只读、不可覆盖、不可原地修补；失败 attempt 也保留。
- 禁止 repository-wide pytest；准备阶段测试不得触发真实 eigensolve。
- 永久输出目录固定为 `/home/guoba/projects/summer-research/maxwell-results/progressive-s1-cross-sections/`。
- 每次 materialization 在永久目录下创建 content-addressed `<campaign-id>/`；不建立或更新 `latest` symlink。
- `Psi` 不重建；报告必须写 `Psi not reconstructed`。
- 冻结 producer 不保存 raw FEM coefficient vectors；S1 的 eigenpair evidence 明确定义为 `n_eff/beta`、residual、normalization 与六分量 sampled complex E/H。报告必须把 raw coefficient vectors 标为 unavailable。

---

## 0. 已冻结的科学与证据决定

以下决定补齐规格留给实施计划的细节，执行者不得临场改变。

### 0.1 正式 case IDs 与坐标

所有单体截面以原点为基准；domain 是 `[-W/2,W/2] × [-H/2,H/2]`。表中十进制数固定其 JSON number 数值，但不固定尾随零等词法形式；指纹与字节级对比一律以 `validate_case(record).materialized_record()` 的 canonical JSON 为准。primitive 的具名长度字段序列化为 `{"value": number, "unit": "um"}`；polygon vertices 和 multi-region offsets 按稳定 schema 使用以 um 为单位的裸 JSON numbers。

| case ID | kind | 精确几何 |
|---|---|---|
| `s1-rectangle-anchor` | `rectangular` | width `0.66`，height `0.30` |
| `s1-circle-equal-area` | `circular` | radius `0.251048516156520` |
| `s1-ellipse-equal-area-ar2p2` | `elliptical` | radius_x `0.372365125141519`，radius_y `0.169256875064327` |
| `s1-trapezoid-equal-area` | `polygonal` | `vertex_unit="um"`，vertices `[[-0.40,-0.15],[0.40,-0.15],[0.26,0.15],[-0.26,0.15]]`，逆时针 |
| `s1-slot-g0p10` | `slot` | rail_width `0.33`，height `0.30`，gap `0.10`；producer 给出 x bounds `[-0.38,-0.05]` 和 `[0.05,0.38]` |
| `s1-ridge-equal-area` | `ridge` | base `0.90 × 0.10` 以 y=0 居中；ridge `0.54 × 0.20` 接触 base 上缘并延伸到 y=`0.25` |
| `s1-hybrid-disconnected-g0p10` | `multi_region` | rectangle `0.44 × 0.30` at `[-0.154980976127541,0]`；circle radius `0.144942928382623` at `[0.309961952255082,0]` |

Hybrid 的两个 offset 使 nominal rectangle+analytic-circle 的高折射率面积质心位于 x=0，最近边缘距离在 `1e-12 um` 容差内为 `0.10 um`。固定 polygonalization 会使 realized centroid 约为 `-4.14936e-05 um`；preflight 必须独立计算并保存真实值，不得断言它也严格为零。`geometry_connectivity=disconnected` 只写入 campaign `case-matrix/qualification-evidence`，不塞入 stable schema 未定义的 producer input 或改变 fingerprint；报告不能称它为一根连通波导。Nominal/realized area 也属于 campaign evidence，不是额外 producer case key。

Circle、ellipse 及 hybrid 内 circle 使用冻结 producer 的 `quad_segs=32`，即 128 边 polygonalization。所有 region 都保存 nominal 与 realized area；任何总面积相对 `A0=0.198 um^2` 的 mismatch 大于 `0.001` 时，仅取消 equal-area 排名，不停止有效求解。

### 0.2 数值等级与固定顺序

所有 case 显式使用 `profile=production`、`mode_count=8`、`effective_index_guess=1.7`、`outputs.fields=true`、`outputs.mesh=true`。为保持 sampled-field 物理间距而不是点数恒定，`field_grid_points = 40*domain_um + 1`：4、6、8 um domain 分别使用 161、241、321 点。它只改变只读场采样密度，不改变 FEM mesh 或 eigenproblem，并在 domain comparison 中作为 domain 的固定派生量记录。

| level ID | core/cladding mesh (um) | domain (um) | field points/axis | order | 用途 |
|---|---:|---:|---:|---:|---|
| `m1-coarse` | `0.10 / 0.20` | `4 × 4` | 161 | 1 | 模式身份种子 |
| `m1-medium` | `0.075 / 0.15` | `4 × 4` | 161 | 1 | 中间网格 |
| `m1-fine` | `0.05 / 0.10` | `4 × 4` | 161 | 1 | 正式 nominal-domain 解 |
| `d6-fine` | `0.05 / 0.10` | `6 × 6` | 241 | 1 | domain check |
| `o2-fine` | `0.05 / 0.10` | `4 × 4` | 161 | 2 | 仅 slot/ridge |
| `m1-ultrafine` | `0.0375 / 0.075` | `4 × 4` | 161 | 1 | 最多两个自适应 mesh extra |
| `d8-fine` | `0.05 / 0.10` | `8 × 8` | 321 | 1 | 最多两个自适应 domain extra |

固定 30 次顺序为：rectangle 四级；然后依次 circle、ellipse、trapezoid、slot、ridge、hybrid 的三网格与 d6；最后 slot o2、ridge o2。即 `4 + 6×4 + 2 = 30`。

### 0.3 模式身份与 overlap

- Coarse seed 中，tracked principal 是本次返回的 bound modes 中 `Re(n_eff)` 最大者；若未返回 bound mode，则用返回集中 `Re(n_eff)` 最大者跟踪 cutoff candidate。因为 `mode_count=8,n_guess=1.7` 是有限 shift-invert 谱窗，两种称呼都不得写成全谱 fundamental 或全部模式。
- Bound 条件必须同时满足 producer `bound=true`、`1.44 < Re(n_eff) < 2.0`、`power_w > 0`；producer 字段与重算结果不一致时，该 bundle 为 `measurement-invalid`。
- 模式匹配使用全部 8 个 returned modes，但只有触及 bound mode 或本节定义 cutoff candidate 的 track 进入结论。每侧先按 `(Re(n_eff) descending, raw_mode_index ascending)` 排序；从首个未分配元素开始，取以它为首项且满足 `cluster_max-cluster_min<=1e-4` 的最长连续 prefix 作为下一簇，随后继续扫描。该 left-to-right longest-prefix greedy 是唯一 partition；不得在 `{a,b}` 与 `{b,c}` 间任选，也不得用链式相邻合并得到总宽超门的簇。
- 对所有同维 cluster pair 在 161/81 两个公共网格计算 subspace score `q=min(min(sigma_161),min(sigma_81))`；singleton 的 `q=min(O_161,O_81)`。只有 `q>0.5` 的 real edge eligible；每个 real cluster 各配一个 weight `0.5` 的 private dummy。全局 assignment 先最大化总 weight，绝对差 `<=1e-12` 的最优解再按左侧排序后所得右侧 raw-index tuple 做 lexicographically smallest tie-break，dummy sentinel 固定为 `mode_count=8`。因此 `q<=0.5` 必须 unmatched，不得强配给 radiation mode。best/second eligible real-edge margin `<=1e-3` 且两侧不能形成同维预注册 cluster 时，记录 `mode-identity-ambiguous`；不能事后按 raw index 选人。
- 简并簇两侧维数必须相等。以同一功率内积建立 Hermitianized `G_L,G_R` 和交叉矩阵 `X`；要求 Gram 正定、condition number `<=1e8`。令 `M=G_L^(-1/2) X G_R^(-1/2)`，保存 SVD 的 `U,sigma,Vh` 和 raw sigma；任一网格 `max(sigma)>1+1e-6` 为 `measurement-invalid`，仅 `1<sigma<=1+1e-6` 可在保留 raw 后为展示 clip 到 1。正式稳定门在两种公共积分网格上都要求 `min(sigma)>=0.98`。簇内 complex `n_eff` 用最小化最大 `abs(Delta n_eff)` 的 bottleneck assignment；并列解在 `1e-12` 内按 raw-index pair tuple 取 lexicographically smallest，最大差必须 `<=1e-4`。不同维或无 eligible cluster edge 时，对任何结论相关 bound/cutoff mode 记身份未解析，并按该比较方向失败，不能称稳定。
- 简并簇只在 sampled fields 上用固定实验室 x/y 坐标建立 `T_ij=∫conj(Ex_i)Ex_j`、`D_ij=∫(conj(Ex_i)Ex_j+conj(Ey_i)Ey_j)`；先分别以 `(A+A.conj().T)/2` Hermitianize。`D` 必须 positive definite 且 `cond_2(D)<=1e8`；求 `T v = tau D v` 后要求每个 `tau` 有限并位于 `[-1e-12,1+1e-12]`。令 numerator=`||Tv-tau Dv||_2`、denominator=`(||T||_2+abs(tau)||D||_2)||v||_2`：denominator>0 时 normalized residual 为两者比值；两者都精确为 0 时 residual 定义为 0；denominator=0 但 numerator>0 时直接 reason=`canonical-residual-zero-denominator`，JSON residual 为 null，不写 infinity。其余要求 residual `<=1e-8`。仅为展示可把容差内 `tau` clip 到 `[0,1]`，raw value 仍保存。相邻 `tau` gap 必须严格大于 `0.02` 才称个体唯一。
- 161 与 81 公共网格各自建立并求解 canonical generalized eigenproblem。每次先 D-normalize，使 `v^H D v=1`，再以 coefficient absolute value 最大（`<=1e-12` 并列取最小 raw mode index）的分量旋转为非负实数；随后按 `(tau_raw descending, original_eigensolver_column ascending)` 排序，排序后的 rank 就是从 0 开始的 `canonical_index`，从而对 eigensolver column permutation/phase 不变。每个 endpoint 内，同 canonical index 的 161-derived 与 81-derived coefficients 分别作用到同一 raw modes，并都在 nested 81 grid 重建六分量场，phase-fixed power overlap 必须 `>=0.98`。左右数值等级间也在各自 161/81 解中按同 canonical index 配对，并在对应公共网格要求 individual overlap `>=0.98`；所有 overlap 沿用 overshoot/正 self-product 门。任何 D/`tau`/residual/gap/endpoint-cross-grid/cross-level canonical-overlap 门失败时只报告 stable subspace，canonical individual 的 `A_eff/confinement/TE` 为 JSON `null`/CSV empty，case 为 `measurement-invalid`，不得支持 `accepted` 或 H-shape。非严格简并时的线性组合只作 gauge/度量衡接，不得冒充新 eigenpair。
- 同一几何的 stable case 必须覆盖所有在任一正式比较侧“被这次 8-mode 搜索返回且为 bound”的 tracks；即使 tracked principal 单独稳定，任一 returned bound track 在 mesh 方向未稳定仍是 `grid-sensitive`，在 domain/order 方向未稳定则是 `sensitivity-failed`。报告必须写 `modal_coverage=search-window-limited`，只能说“在返回的 8 个中至少有 N 个稳定 bound tracks”，不得声称物理总模式数为 N。

从 `fields.npz` 在固定公共窗口 `[-1.9,1.9]^2 um` 的 `161×161` 和其 nested `81×81` 网格插值 E/H；复数实部和虚部分别用 `scipy.interpolate.RegularGridInterpolator` 线性插值。左共轭、对称功率积定义为：

```text
C(a,b) = 1/2 ∫ [conj(Ea) × Hb + Eb × conj(Ha)] · z_hat dA
O(a,b) = abs(C(a,b)) / sqrt(abs(C(a,a) C(b,b)))
phase_rotation_for_b = exp(-i arg(C(a,b)))
```

其中只使用横向 `Ex,Ey,Hx,Hy`。积分使用 `numpy.trapezoid`，坐标的 um² 常数在 normalized overlap 中相消。`O > 1+1e-6`、非有限 self-product 或非正 self-product 都是 `measurement-invalid`；仅 `1 < O <= 1+1e-6` 可在保留 raw value 后钳制到 1。正式 overlap 要求 `O_161>=0.98` 且 `O_81>=0.98`，两者和差值全部保存。

原生 sampled-power 在每个 bundle 的全部 native grid 上计算，坐标必须先用 `x_m=x_um*1e-6`、`y_m=y_um*1e-6` 转为 SI；同时用每二点的 nested grid 复算。只对进入 bound/cutoff 追踪或结论的模式要求正向、`abs(P_native-power_w)/abs(power_w)<=0.02` 且 `abs(P_native-P_nested)/abs(P_native)<=0.01`；其他 radiation modes 的结果只作诊断，不使整个 bundle 失效。

简并 canonical fields 的 sampled `A_eff`、confinement 和 TE 分别按冻结 FEM 公式复算：`(∫|E_t|²)²/∫|E_t|⁴`、`∫core epsilon|E|²/∫all epsilon|E|²`、`∫|Ex|²/∫(|Ex|²+|Ey|²)`。core mask 由 realized Shapely polygon 在公共网格上生成。每个标量同时在 161/81 网格上计算；跨等级正式门使用 `fine-grid drift + left nested difference + right nested difference <= original limit`。原 producer scalar 仍原样保存，不与旋转后 sampled scalar 混用。

首个 coarse anchor bundle 对全部 8 个模式用固定 `phi=0.731 rad` 的人工全局相位复制做 self-contract：原场与 `exp(i phi)` 倍场必须得到 overlap `1±1e-10`，恢复 wrapped phase 误差不超过 `1e-10 rad`，self-product 有限且为正。这只验证 producer fields 与 phase-fix 公式；真正跨网格 overlap 必须等 medium bundle 出现后再判。

### 0.4 比较与门槛

- Mesh 正式门使用 `m1-medium ↔ m1-fine`；`coarse ↔ medium` 只用于身份连续性和趋势记录。
- Domain 正式门使用 `m1-fine ↔ d6-fine`。
- Order 门使用 `m1-fine ↔ o2-fine`，并采用与 mesh/domain 相同的 drift 阈值。
- 若运行 mesh extra，最终救援门使用 `m1-fine ↔ m1-ultrafine`；若运行 domain extra，使用 `d6-fine ↔ d8-fine`。原失败证据不得隐藏。
- `Delta n_eff` 使用复数差的模；effective-area relative drift 为 `abs(A_new-A_old)/abs(A_new)`；confinement 和 TE fraction 使用绝对差。
- 每个被称为 stable 的 mode 必须满足：`abs(Im(n_eff))<=1e-8`、eigen residual `<=1e-8`、power error `<=1e-6`、`abs(Delta n_eff)<=1e-4`、两个公共网格 overlap 都 `>=0.98`、effective-area drift `<=0.01`、confinement drift `<=0.01`、TE-fraction drift `<=0.01`，并在每个 applicable final pair 两端保持相同 bound classification。单 bundle 门应用于所有在任一正式比较端点 bound 的 track，以及 no-bound 判定中的 cutoff-candidate track；不用无关 radiation mode 否决一个 case。
- Anchor 的旧 1C 比较使用 `m1-fine` principal `Re(n_eff)`，要求与 `1.5129597347474169` 的绝对差 `<=0.003`。

### 0.5 自适应等级、最终比较对与 no-bound

自适应候选池只包含 artifact-valid、至少能形成 mesh/domain 比较，且没有不可被该 mesh/domain extra 改变的 order、artifact 或 per-bundle quality 终态的 case。对每个在比较任一侧 bound 的 track 计算各门使用率：上限门为 `observed/limit`，overlap 为 `(1-overlap)/0.02`。若 matched track 两侧 bound classification 不同，或两侧都无 bound mode，则把相应 tracked/cutoff-candidate 纳入 `Delta n_eff/overlap` score，并加入 `cutoff_use=max(1e-4,abs(Delta n_eff))/distance_to_1.44`；该 use 归属当前 mesh 或 domain pair。case-direction score 是该方向全部适用 track 和指标的最大值。

- cutoff distance 固定为 `d=min(abs(Re(n_eff_left)-1.44),abs(Re(n_eff_right)-1.44))`。若 `d<=1e-12`，`cutoff_use` 取有限 sentinel `1e12`；否则取 `min(1e12,max(1e-4,abs(Delta n_eff))/d)`。所有 component/case scores 同样 cap 于 `1e12`，因此 exact cutoff 不除零、不产生 canonical JSON 禁止的 infinity，并确定性排在普通有限 margin 前。
- 每个 case 只保留 mesh/domain 中 score 较大的方向；差值 `<=1e-12` 时选 mesh。再按 score 降序、case ID 升序选最多两个 case。
- mesh 入选只运行 `m1-ultrafine`；domain 入选只运行 `d8-fine`。Mesh/domain bound crossing 是明确的 cutoff-sensitive 候选；order crossing、artifact 或 per-bundle quality 不触发 extra。
- 最终 mesh pair 是入选时的 `m1-fine↔m1-ultrafine`，否则为 `m1-medium↔m1-fine`；最终 domain pair 是入选时的 `d6-fine↔d8-fine`，否则为 `m1-fine↔d6-fine`；order pair 对 slot/ridge 始终为 `m1-fine↔o2-fine`。
- 若上述每个适用最终 pair 两侧都未返回 bound mode，且每个 pair 中最高 `Re(n_eff)` 距 `1.44` 都大于 `max(1e-4,abs(Delta n_eff))`，只记录 `no-bound-found-in-requested-eight`。因为全谱 coverage 未被证明，它不是“稳定 no-bound”负物理，case 终态为 `unsupported`/`spectral-coverage-insufficient-for-no-bound`。任一 pair 靠近 cutoff 时仍用对应 mesh/domain extra 尝试解决该 returned track 的 crossing；救援后仍不得扩大为全谱断言。
- 任一 applicable final pair 仍 bound↔unbound crossing 时不得 `accepted`：mesh crossing 为 `grid-sensitive`/`bound-classification-crossing`，domain 或 order crossing 为 `sensitivity-failed`/同 reason。未入选 extra 的 formal crossing 直接按该方向失败；rescue 后只以 final pair 判 crossing，但原 pair 仍进入 evidence/envelope。
- 未入选但已越 mesh 门的 case 保留 `grid-sensitive` 并写明“固定 extra 预算未救援”；越 domain/order 门的 case 保留 `sensitivity-failed`。不得挪用预算。

### 0.6 四层状态和停止转换

Producer、attempt、bundle/case 和 stage 状态不得混用：

| 层 | 封闭值 | 转换规则 |
|---|---|---|
| producer | `accepted`, `rejected`, `null` | 原样保存 `result.json.status`；没有完整 result 时为 `null`。S1 七个 input 的 `reference` 都为 `null`，旧 1C 只由 campaign analysis 比较。 |
| attempt | `reserved`, `spawned`, `completed`, `interrupted` | 由 append-only events 推导；`reserved` 立即占用一次 34 次预算，不原地改状态文件。 |
| bundle/case | `accepted`, `rejected-physics`, `grid-sensitive`, `sensitivity-failed`, `measurement-invalid`, `failed`, `unsupported` | 这是规格的七值集；证据不足时 JSON 为 `null`，不造第八个状态。 |
| stage decision | `advance`, `stop-complete`, `blocked` | `blocked` 不是 bundle/case status；必须带 `blocker_reason`。 |

完整七文件 bundle 通过 hash/schema/unit/field/power 测量合同时，bundle 在 `screening` 证据级为 `accepted`；完整但合同无效为 `measurement-invalid`；缺失/不完整为 `failed`。有限但越门的 `Im(n_eff)`、residual 或 power error 表示 eigensolve/normalization 证据没有通过预注册数值质量门，导致 `measurement-invalid`，reason 分别为 `imaginary-neff-quality`、`eigen-residual-quality`、`power-normalization-quality`；它们不是负物理，也不得支持 advance。

若简并 subspace 本身通过 Gram/SVD/overlap/`n_eff` 门，但 canonical individual 的 D-SPD/condition、`tau` range、generalized residual、gap 或双网格 individual overlap 门失败，case 为 `measurement-invalid`、reason=`canonical-individual-metrics-unidentifiable`（overlap 子原因另存 `canonical-individual-identity-unstable`）；stable subspace/multiplicity evidence 仍标 `metrics_still_usable=true`，个体 scalar 保持 null，不能支持 `accepted` 或 H-shape。

公共 blocker 的判等不是“两个 case 都失败”或任意相同 reason。唯一允许产生非 null `common_failure_key` 的 frozen mapping 为：

```text
artifact-file-set-contract              -> artifact:file-set:v1
artifact-manifest-contract              -> artifact:manifest:v1
artifact-input-contract                 -> artifact:canonical-input:v1
artifact-fingerprint-contract           -> artifact:fingerprint:v1
artifact-environment-contract           -> artifact:producer-environment:v1
artifact-field-array-contract           -> artifact:field-array:v1
artifact-mode-index-contract             -> artifact:mode-index:v1
measurement-field-axis-contract          -> measurement:field-axis:v1
measurement-poynting-definition-contract -> measurement:poynting-definition:v1
measurement-overlap-definition-contract  -> measurement:overlap-definition:v1
measurement-core-mask-definition-contract -> measurement:core-mask-definition:v1
```

前七项只表示一个已声称 complete 的 bundle 违反固定 artifact/schema/lineage contract；缺失/partial producer output 使用 `producer-bundle-incomplete`，不在 mapping。后三项只表示公式无法按预注册坐标、单位或 identity self-contract 定义；数值越门不映射。`CommonFailureEvidence` 的 exact keys 为 `case_id,common_failure_key,triggering_reason_codes,source_refs`，后两项分别为排序去重的 `list[str]` 和排序去重的 `list[FileRef]`；每条 `source_refs` 至少含一个实际触发该记录的 finish event，比较/analysis 失败则列出所有相关 attempt finish refs。最早证据 ordinal 从这些 hash-verified finish events 取最小值，不从目录名或报告时间猜测。同一 case 的多 attempt/level 对同一 key 只计一次；只有两个不同 case ID 各有同一非 null key 才命中，若同时命中多个 key，则按 `(第二个独立 case 首次证据的 finish ordinal, common_failure_key)` 取 lexicographically smallest，stage reason 固定为 `common-evidence-definition-failure:<key>`。缺失/incomplete/process exit、retry exhaustion、`Im(n_eff)`/residual/power quality、overlap/Gram/canonical 数值门、mode identity、mesh/domain/order/cutoff/bound crossing、no-bound、area mismatch、anchor disagreement 和任何物理/性能门全部明确不映射；它们按本 case 状态处理。所有 runner、analysis、fixed/complete 和 verifier 必须调用同一个 pure mapping/reducer，且 `qualification-evidence.json` 保存每个 case 的完整 records。

最终 case 转换顺序固定为：稳定 workflow 无法表达 geometry/physics→`unsupported`；缺失 bundle 且允许的重试已用尽→`failed`；完整 bundle 测量/数值质量/identity 合同失效→`measurement-invalid`；domain/order（含 bound crossing）失败→`sensitivity-failed`；最终 mesh pair（含 bound crossing）失败→`grid-sensitive`；只有当全部适用 artifact/quality/identity/stability 证据有效后仍是 requested-eight no-bound，才→`unsupported`/`spectral-coverage-insufficient-for-no-bound`；仅当未来 S1 证据出现一个测量有效、数值稳定但未通过独立物理门的情形时才用 `rejected-physics`；其余全部门通过→`accepted`。同时命中时按本句先后顺序取首个，但 rejection ledger 保留全部失败门；因此 no-bound 与 residual/power/overlap failure 并存时绝不掩盖为 spectral-coverage unsupported。

Anchor 的旧 1C mismatch 记 case `sensitivity-failed`，reason 固定为 `cross-producer-anchor-disagreement`；这是对 producer/realized-geometry 敏感性的交叉检查，不是声称 Maxwell 方程无解，并令 stage `stop-complete`。Stage decision 的精确优先级为：preflight 或两个独立 case 重复同一非 null §0.6 `common_failure_key` 时 `blocked`；否则 valid termination request，或 34 硬上限到达但 mandatory/selected evidence 尚未全部 terminal 时一律 `stop-complete`；否则 anchor 失败、没有任何新形状形成至少一个可靠 returned bound track 的 `accepted` 结论，或正常完成但不满足进入建议时为 `stop-complete`。只有 stage 机械达到 normal `complete-enabled`、不存在 termination/incomplete-hard-cap、anchor accepted、至少一个新形状得到上述可靠有限谱窗结论且最终 audit 完整时才写 `advance`。`advance` 只是建议，不授权 S2。

### 0.7 冻结 lineage

- `environments/requirements-linux-2d.lock` SHA-256：`5f4f42697ae09fd29f9d3b377bd1521658fe1808bf770f3f6f50a362d54bc98a`。
- 冻结 solver-source 文件清单的 canonical aggregate SHA-256：`54c126f547966b4a5b407849c54ad070e6ce3f863786771c252e981aa9a34926`。算法是按路径排序，对每个文件写一行 `<file_sha256><two spaces><relative_path>\n`，再对整段 UTF-8 bytes 做 SHA-256。
- 旧 1C 的权威 WSL 选择记录是 `assets/experiments/wsl_validation/summary.json`，SHA-256 为 `a23dde558cf60ff0ac4527578016616a2081ff1a7afb9fd9a50003d29ad8c003`；它固定选择 `assets/experiments/wsl_validation/1c_rectangular/cfc9d1f85d156c63f59c8b7188a59b78a675c24526b24eba99f1c55047ca265b/`。
- 该 WSL bundle 的 `manifest.json`、`result.json`、`1c_results.json` SHA-256 分别为 `02762145f18895b666adb66a4565b9729ca2656d8eb3fce7a178aad0af08aeda`、`b0bc6cc1029ffeca08aa5984a215dc6755b79373114598998dae6446d7d00cd2`、`7a3b232dcc337a5ca7a027d7fad15bf5b28a6f899c2cd374a1d0469fc817c9f8`。
- Windows Notes 交叉平台背景文件 `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/rectangular/1c_results.json` 的 stable SHA-256 为 `eb52046d74956c1b11a83c2524b857ffd4a3f0306f65437d166147f3380bfd11`。
- 旧 1C 只提供 geometry/material/wavelength 与 principal `n_eff`；不得用旧 fields 验证 generic producer 的 artifact、phase 或 overlap contract。
- 只读背景锚点 `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/triangular/1d_results.json` 和 `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch02/uniform_pair/2a_results.json` 的 SHA-256 分别为 `f0b9f0f6b6b54a87dfff1002929cbad1bfeaac48e6140421852ef7b0c11e2c01` 和 `b29865a25fc90c1440c2ec96c34c5f09f8d0cee53588d3053bb5ce2705b29f66`；它们只进入 background index，不能代替七个 S1 case 或消耗预算。
- 研究规格 SHA-256：`a37aea0708c2fe996a133f9bd1b5aa0ef2f74c91c11fcb2e7d8b8e871ae7ccaa`；该修订明确有限 8-mode shift-invert 搜索窗不能证明全谱 no-bound，把 S1 eigen 数值质量失败与有限器件负物理分开，冻结跨形状 `d6-fine` 中心与保守 drift envelope，并规定终局报告修正走独立 0-solver correction campaign。
- S0 最终 `generation-manifest.json`、`results-index.csv`、`convergence-summary.csv` SHA-256 分别为 `26feee524c71a642934240b8ff6971f79cc9c11c66e230d4222d2af7710d7b1d`、`fcb25b5c9583934f3b4864ba1f28220fcfd4c083151e6467f5f27bf442f06253`、`eccf71dc4fedf0dd32e82205ed86492f0ec593e57101fc6f04197708ab897974`。该目录的 `literature-comparison.md` 和 `research-summary-zh.md` SHA-256 分别为 `b1af4c2818527c80534c98211f49d7bb2d5d0b56d0c441a999a156d58b840563`、`6ce62427bd6ff5204c276077183a5a73c2fcc9a38c32d37dbdb1f53e1bfaabc2`。它们只作背景，S1 不改写 S0 结论。

### 0.8 可证伪问题、环境与证据级别

Manifest 固定四个研究问题，最终各写 `supported/refuted/inconclusive`：

1. `H-anchor`：generic rectangle 在全部门下稳定，且 fine principal `Re(n_eff)` 与旧 1C 相差 `<=0.003`。
2. `H-new-stable`：至少一个新截面对本次返回的 8 模集中至少一个 bound track 得到 `accepted`。
3. `H-shape-resolved`：只比较 equal-area eligible、case=`accepted` 且各自 tracked principal 是所有适用比较上稳定 returned bound track 的两侧。跨形状中心值一律取所有 case 共有的 `d6-fine` tracked-principal `Re(n_eff_i)`；每侧经验 sensitivity envelope 为 `u_i=max(1e-4,max(abs(Delta n_eff) over every applicable original mesh/domain/order pair and every rescue pair))`。被 rescue 取代的原失败 pair 仍进入 envelope，不能只留较小的 rescue drift。仅当 `abs(Re(n_eff_i)-Re(n_eff_j))>u_i+u_j` 才为 `supported`。这个 `u_i` 是预注册保守经验分辨率包络，不是严格误差上界；不足两侧时 `inconclusive`。
4. `H-window-topology`：连接标签来自 realized geometry：connected 组为 rectangle/circle/ellipse/trapezoid/ridge，disconnected 组为 slot/hybrid。只在两侧 case 均 `accepted` 时，比较共同 `d6-fine` level 上 producer/recomputed bound 一致且其 track 已通过所有 applicable final-pair stability/classification 门的 returned-bound-track count；存在一对 count 不同时仅支持“本有限窗内 topology-labelled groups 有关联差异”，不得归因于连接性或推广为物理总 multiplicity。count 相同、任一侧不稳定或没有 eligible 跨组 pair 时一律 `inconclusive`，不使用未预注册的场子空间相似度事后下结论。

三值 outcome truth table 固定如下，不允许报告器自行解释：

- `H-anchor`：全部 numerical/identity gates 与旧 1C 门均通过→`supported`；numerical/identity evidence 有效但仅旧 1C `0.003` 门失败→`refuted`；任何 artifact/measurement/stability/identity evidence 缺失或无效→`inconclusive`。
- `H-new-stable`：任一新形状具有至少一个可靠 returned bound track 且 case=`accepted`→`supported`；六个新形状全都完成、returned-window evidence 有效稳定且均无这种 accepted bound track→`refuted`；否则→`inconclusive`。这里的 refuted 也只针对 requested-eight returned window。
- `H-shape-resolved`：至少一个 eligible pair 严格越过 `u_i+u_j`→`supported`；至少两个 eligible cases 且所有 pair 都不越过→`refuted`；不足两个 eligible cases→`inconclusive`。
- `H-window-topology`：存在 eligible 跨组 pair 且 returned-bound-track count 不同→`supported`；其他所有情形→`inconclusive`。由于形状混杂和有限谱窗，本 S1 不把“count 相同”升级为 `refuted`。

Producer `environment.json` 的 exact key set 为 `python,platform,packages,backend`。`packages` key set 必须精确为 `femwell,scikit-fem,gmsh,meshio,numpy,shapely`，版本依次为 `0.1.12,12.0.2,4.15.2,5.3.5,2.5.2,2.1.2`；Python 为 `3.12.3`；backend 精确为 `FEMWELL full-vector cross-section eigenmode solve`。`platform` 不硬编码 kernel 版本，但必须与本 campaign accepted preflight `LineageExpected.producer_environment` 保存的字符串字节相等；后续异时/异机只读审计不得拿审计机当前 `platform.platform()` 替换该 frozen expected。Analysis 另外冻结 SciPy `1.18.0`，不伪造 producer environment 中不存在的 SciPy key。

证据级别逐 bundle/case 落盘：单个合同有效 bundle 最多是 `screening`；mesh 门通过是 `converged`；全部适用 mesh/domain/order/identity 门通过是“对 realized producer geometry 且仅对 requested-eight returned tracks 的 `numerically-qualified`”。因为无全谱 completeness proof，不单独授予无限定语的 modal-coverage qualification。S1 不授予 `function-qualified`，也不把 polygonalized circle/ellipse 推广为解析边界。任一 case realized-area mismatch `>0.001` 只取消该 case 的 equal-area 跨形状排名，不取消其自身稳定性结论，也不影响其他 eligible case 之间的比较。

### 0.9 Canonical JSON 和 content-addressed identity

```python
def canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
```

- SHA-256 均为 64 位小写十六进制；UTC 为 `YYYY-MM-DDTHH:MM:SS.ffffffZ`；inventory 按 campaign-relative POSIX `relative_path` 的 UTF-8 bytes 升序。
- `FileRef` 的完整 key set 为 `relative_path,bytes,sha256`，只引用已在 campaign root 内发布的文件；拒绝绝对路径、`..`、symlink 或 resolve 后逃出 campaign root 的项。
- `SourceRef` 的完整 key set 为 `base_role,path,bytes,sha256,source_commit`，只引用 campaign 外部的只读来源。`base_role` 封闭为 `implementation-worktree|project-root|results-root`；前两者的 `path` 必须是对应已记录 base 的 POSIX-relative path，`source_commit` 为 40-hex commit；`results-root` 的 `path` 必须是 resolve 后仍位于固定 `/home/guoba/projects/summer-research/maxwell-results/` 下的绝对路径，`source_commit=null`。三类都拒绝 symlink 和越界；manifest 另保存各 base 的绝对 canonical path。不得把 SourceRef 当 FileRef 或反之。
- 所有 ID seed 排除 ID 自身、最终目录名、mtime、inode 和 directory iteration order；下述 record 的未知 key 一律拒绝。

三类 runtime code inventory 的成员集合完全相同且固定为以下三个 repo-relative 路径，按 UTF-8 path 排序保存 `SourceRef(base_role="implementation-worktree")`；不得自动扫描目录，也不得遗漏 CLI 实际 import 的其中任何一个：

```text
scripts/progressive_s1_contract.py
scripts/progressive_s1_analysis.py
scripts/run_progressive_s1_cross_sections.py
```

`campaign_code_inventory`、`analysis_code_inventory` 和 `report_code_inventory` 分别在对应 seed 建立时重算这三个文件的 bytes/hash/implementation commit；case JSON、spec、plan 的已复制版本属于 campaign `FileRef` frozen inputs。`solver-source-inventory.json` 单独保存 §0.7 冻结 closure 每个文件的 `SourceRef`，其 ordered hashes 必须重算出 aggregate `54c126f...`；测试文件不属于 runtime inventory。

`CampaignSeed` 的完整 key set 为 `schema_version=1,kind="progressive-s1-campaign-seed",output_root,solver_baseline_commit,solver_source_sha256,lock_relative_path,lock_sha256,campaign_code_commit,campaign_code_inventory,frozen_input_inventory,budget`，其中 `campaign_code_inventory` 为上述 `SourceRef` list。`frozen_input_inventory` 为 `FileRef` list，覆盖已复制 spec、plan、七个 base cases、全部 mandatory/adaptive materialized inputs、case matrix、invocation plan、`solver-source-inventory.json` 和 `background-source-inventory.json`；后两项分别保存 stable solver closure 与全部旧 1C/triangle/uniform-pair/S0 外部原件的 `SourceRef`。这些先写在 output-root 同文件系统的临时目录。

```text
campaign_id = "s1c-" + sha256(canonical_json_bytes(CampaignSeed))
campaign_root = output_root / campaign_id
```

Seed 不含 campaign ID/root、created time 或 manifest。由 seed 算出 ID 和可预知的 final absolute root 后，在 output-root 同文件系统但 final root 之外的临时目录内最后写完整 `campaign-manifest.json`（含 seed、ID、final root、created UTC），对全部 file/directory fsync，再以单次 atomic rename 发布整个 campaign root。同 ID 已存在必须拒绝覆盖；rename 前崩溃只留下未发布 quarantine，不出现可见的半 campaign。

Preflight 使用独立的不可变 content-addressed record，不改写 campaign manifest。`CommandEvidence` 的完整 key/type 为 `argv:list[str],exit_code:int,stdout_utf8:str,stderr_utf8:str,parsed:object|null`。`GeometryAuditEntry` 为 `case_id:str,input:FileRef,status:"passed"|"failed",blocker_reason:str|null,nominal_area_um2:float|null,realized_area_um2:float|null,relative_area_error:float|null,realized_centroid_um:[float,float]|null,bounds_um:[float,float,float,float]|null,domain_bounds_um:[float,float,float,float]|null,strictly_contained:bool|null,minimum_gap_um:float|null,geometry_connectivity:"connected"|"disconnected"|null`；成功时除不适用 gap 外 measured fields 非 null/reason null，异常或门失败时忠实保存已得值、其余 null 和 machine reason。

`ProducerEnvironmentExpected` 的 exact keys 为 `python,platform,packages,backend`，取值严格按 §0.8；`AnalysisEnvironmentExpected` 的 exact keys 为 `python,platform,scipy`，分别为同一解释器的 `3.12.3`/platform bytes 和 `1.18.0`。`AuditGate` 的 exact keys 为 `name:str,passed:bool,expected:object|null,observed:object|null,reason:str|null`，expected/observed 只允许 canonical JSON finite primitives。`LineageExpected` exact keys 为 `solver_baseline_commit,solver_source_sha256,lock,producer_environment,analysis_environment,background_refs,spec,plan,campaign_code_inventory`；`LineageObserved` exact keys 为 `head_commit:str|null,solver_diff_clean:bool|null,solver_source_sha256:str|null,lock:SourceRef|null,producer_environment:object|null,analysis_environment:object|null,background_refs:list[SourceRef],missing_background_paths:list[str],spec:FileRef|null,plan:FileRef|null,campaign_code_inventory:list[SourceRef],missing_campaign_code_paths:list[str]`。`LineageAudit` exact keys 为 `status:"passed"|"failed",blocker_reasons:list[str],solver_source_inventory:FileRef,expected:LineageExpected,observed:LineageObserved,gates:list[AuditGate]`。因此 package/platform/backend mismatch、missing external file 或 audit exception 都可生成完整 canonical blocked evidence，而不是伪造 expected 为 observed。

`PreflightSeed` 的完整 key set 为 `schema_version=1,kind="progressive-s1-preflight-seed",campaign_id,created_at_utc,campaign_manifest:FileRef,preflight_code_inventory:list[SourceRef],capabilities:CommandEvidence,checks:list[CommandEvidence],geometry_audit:list[GeometryAuditEntry],lineage_audit:LineageAudit,solver_invocations:int,status,blocker_reason`。`checks` 按七个 case 固定顺序且恰为 7 项；`solver_invocations` 必须为 0；`status` 只能是 `accepted|blocked`，成功时 `blocker_reason=null`，失败时为非空 machine reason。它不是 §0.6 的 stage decision。`preflight_id="s1p-"+compact(created_at_utc)+"-"+sha256(canonical_json_bytes(PreflightSeed))`，`preflight-report.json` 等于 seed 加 `preflight_id`。

每个 campaign 只允许一次已发布权威 preflight。命令在同一 flock 下先确认固定目标 `preflight/authoritative/` 不存在，在 campaign root 同文件系统但位于其外部的临时目录内写完 report 与 `preflight-authority.json`、file/directory `fsync`，再以单次 atomic rename 发布整个目录。`PreflightAuthority` 的完整 key set 为 `schema_version=1,kind="progressive-s1-preflight-authority",campaign_id,preflight_id,preflight_report:FileRef,status,created_at_utc,authority_id`，ID 对排除自身的 canonical payload 做 SHA-256。CLI stdout 的 preflight root 固定为该 `preflight/authoritative/` 绝对路径。已发布后任何重跑一律拒绝；blocked authority 永久禁止该 campaign authorize。若进程在 rename 前崩溃，外部临时目录只是未发布 quarantine，可保留审计但不属于 campaign；因为没有权威状态，允许重新执行 preflight。rename 后 report 与 authority 必然同时可见，不存在半发布恢复态。若需改 campaign code，必须 materialize 新 campaign ID。

`AnalysisSeed` 的完整 key set 为 `schema_version,kind,campaign_id,created_at_utc,scope,parent_analysis_manifest,termination_request,analysis_code_inventory,source_inventory`；`termination_request` 类型固定为 `FileRef|null`，逐字节承诺分析创建时固定 termination path 的当前状态；`analysis_code_inventory` 为固定三文件 `SourceRef` list；scope 为 `{kind: anchor|case|fixed|complete, case_id: string|null}`。`source_inventory` 用 `FileRef` 冻结本次实际读取的 campaign manifest、preflight、authorization、termination（若存在）、ledger events、published bundles、已复制 background evidence index 和 adaptive selection；外部 background 原件身份另以其中保存的 `SourceRef` 表达。运行中不再扫描新文件。

```text
analysis_id = "s1a-" + compact(created_at_utc) + "-" + sha256(canonical_json_bytes(AnalysisSeed))
```

Analysis manifest 通常 inventory 全部 analysis outputs 并排除自身；`scope=fixed` 是唯一例外，还必须排除 `adaptive-selection.json`。Fixed analysis 先冻结其他 outputs 与 manifest，随后 selection 单向引用该 manifest；runner/verifier 将 manifest 与 selection 作为一对独立 hash-bound parents，并要求相对 manifest inventory 的唯一额外文件正是 `{analysis-manifest.json,adaptive-selection.json}`。不得把 selection 塞回它所引用的 manifest。

`ReportSeed` 的完整 key set 为 `schema_version,kind,campaign_id,created_at_utc,analysis_id,analysis_manifest,report_code_inventory`；`report_code_inventory` 为固定三文件 `SourceRef` list；`report_id` 以同样规则为 `s1r-<compact-utc>-<sha256>`。Analysis 可多次创建新 UTC/ID，parent 只能由 CLI 显式给出；但每个 campaign 只允许一次 authoritative finalize。Finalizer 在同一文件系统的 campaign-root 外部临时目录生成完整 report、`report-manifest.json` 和下述 terminal authority，全部 fsync 后以单次 atomic rename 发布为固定 `reports/authoritative/`。Report identity 由 manifest 内 `report_id` 给出，不依赖目录名；rename 前崩溃只留下未发布 quarantine，可用同一 complete analysis 重试。Analysis manifest 的 output inventory 排除自身；report manifest 明确排除自身和 `terminal-authority.json`，后者在所有 report payload/hash 完成后才单向引用 manifest/decision。

JSON 中 complex scalar 一律编码为 exact key set `{"real": finite-float,"imag": finite-float}`，禁止 Python complex、NaN 或 infinity。任何 Gram/cross/SVD/canonical-basis 数值 array 先转为 C-contiguous little-endian `<c16` 或 `<f8`，用 `numpy.save(...,allow_pickle=False)` 写入 `arrays/<file-sha256>.npy`；JSON 只保存 `ArrayRef`，其完整 key set 为 `file:FileRef,dtype:"<c16"|"<f8",shape:list[int]`。`qualification-evidence.json` 通过这些 hash-bound refs 与 scalar objects 构成权威全精度记录；不得在 JSON 与 NPZ/list 两种编码中任选。

### 0.10 Authorization、adaptive selection 和阶段状态机

Authorization 文件只在取得同一 campaign flock 后发布，完整 key set 为：

```text
schema_version=1, kind="progressive-s1-authorization",
campaign_id, campaign_root, stage, allowed_actions,
preflight_id, preflight_report,
anchor_analysis_manifest, anchor_decision,
claim_count_before, max_new_claims, campaign_claim_ceiling,
authorization_message_utf8, authorization_message_sha256,
authorized_at_utc, authorization_id
```

`preflight_report` 是显式 `--preflight-root` 内 `preflight-report.json` 的 `FileRef`；authorize 必须逐字节验证其 ID、campaign、runtime inventory、`status=accepted`，并验证固定 `preflight-authority.json` 恰好引用它。blocked authority 不能授权。`authorization_id="s1auth-"+sha256(canonical_json_bytes(payload_without_id))`。Anchor 禁止 `--anchor-analysis-root`，两个 anchor refs 均 null，actions 只含 `run-next:anchor`、`claim_count_before=0`、`max_new_claims=4`、`campaign_claim_ceiling=4`。Main 必须接显式 `--anchor-analysis-root`，验证其 manifest 与 `anchor-decision.json/main_enabled=true`，把两个 FileRef 写入 authorization；actions 只含 `run-next:main,run-next:adaptive,retry:main,retry:adaptive`，并强制 `claim_count_before=4`、`max_new_claims=30`、`campaign_claim_ceiling=34`。其他 N 或 parent 一律在 authority 发布前拒绝，避免留下不可续授权的半预算 campaign。用户若要提前结束只能走 termination。每次 claim 前同时要求未超过 authorization 新增额度、authorization campaign ceiling 和 34 硬上限；runner 还必须从 authorization 反向验证同一 immutable preflight/anchor refs 与命令所给 root 完全一致，不能接受另一个虽 valid 的 analysis。

Authorization 与下述 TerminationRequest 共用一个 `_publish_new_file` 原语：在 campaign root 外、同一文件系统的随机临时目录写完 canonical bytes，`fsync` 文件后用 no-replace hard-link（目标已存在则失败）一次发布到固定路径，再 `fsync` 目标父目录；只有发布成功后才清理外部临时文件。整个验证、生成和发布过程持有 `ledger/run.lock`。因此发布前崩溃只留下 campaign 外的未引用 quarantine，可在重新取得锁后重试；发布后固定文件必然完整，且 authorize 与 terminate/finalize 不可能在各自 precheck 后交错成功。不得先对最终路径 `O_EXCL` 再逐字节写入，也不得用会覆盖目标的 `os.replace` 发布这两个固定文件。

用户若在 campaign 中途明确要求停止，执行窗口只能用 `terminate --message-file` 固化该消息，不能靠口头解释把非终态 ledger finalize。`TerminationRequest` 用上述 no-replace 原子原语发布到 `frozen-inputs/termination-request.json`，完整 key set 为 `schema_version=1,kind="progressive-s1-termination-request",campaign_id,preflight_report:FileRef,ledger_tail:FileRef|null,phase_at_request,claims_at_request,termination_message_utf8,termination_message_sha256,requested_at_utc,termination_id`，ID 对排除自身的 canonical payload 做 SHA-256。零 claim stop 的 `ledger_tail=null`；否则因为命令拒绝 unfinished claim，它必须逐字节引用当时最高 ordinal attempt 的 finish event，并与 `claims_at_request`/连续 ordinal 一致。命令取得同一 nonblocking flock、拒绝 unfinished claim、blocked preflight 或已存在 terminal authority；创建后所有 authorize/new claim/retry 都拒绝，但允许 analyse/finalize/verify。没有真实用户 stop message 时禁止调用。

`adaptive-selection.json` 只能由显式 `fixed` analysis 产生一次，完整 key set 为 `schema_version,kind,campaign_id,created_at_utc,source_analysis_id,source_analysis_manifest,candidate_scores,selected,selection_id`。`candidate_scores` 保存每个可救援 case 的 mesh/domain/case score、dominant kind 和 rank；`selected` 保存 0–2 个 `rank,case_id,kind,planned_id,level_id,input_sha256,case_fingerprint`。`selection_id="s1sel-"+sha256(canonical_json_bytes(payload_without_id))`。Adaptive runner 要求显式 `--selection-path`，并对上述字段逐字节验证，不得重选。

Anchor analysis root 内必须有 `anchor-decision.json`，完整 key set 为 `schema_version,kind="progressive-s1-anchor-decision",campaign_id,analysis_id,case_id="s1-rectangle-anchor",conclusion,reason_code,gate_record_refs,old_1c_comparison,claims_used,main_enabled,decision_id`，ID 同样对排除自身的 canonical payload 做 SHA-256。只有 conclusion `accepted`、claims `=4`、全部 refs/hash 通过时 `main_enabled=true`。Runner 必须验证该文件及 parent analysis manifest，不读人类报告句子作阶段门。

机械阶段门与终局路径为：

```text
preflight accepted -> anchor-enabled
4 anchor bundles + explicit anchor analysis conclusion=accepted -> main-enabled
all 26 mandatory main first attempts terminal + deterministic main retry sweep exhausted (no eligible main ID or retry cap used) + fixed analysis -> adaptive-enabled
all selected adaptive first attempts terminal + deterministic adaptive retry sweep exhausted (no eligible adaptive ID or retry/34 cap used) -> complete-enabled
```

`run-next main` 必须显式验证 anchor analysis manifest/hash；`run-next adaptive` 必须显式验证 fixed analysis 和 selection；不得从目录猜测阶段。第一个 coarse anchor 在 staging 完整后、publication 之前必须依次调用 `validate_bundle`、`sampled_poynting_evidence`、`audit_anchor_seed_contract(phi=0.731)`。任一 anchor attempt 的 artifact/self-contract/measurement-invalid/failed producer outcome 都不发布为 usable evidence、不重试、写 fixed terminal reason 并禁止后续 anchor spawn；正常 accepted 的前 1–3 个 bundle 不是 terminal。Runner 绝不直接写 `next-stage-decision.json`，因为该对象必须引用尚未生成的 report ID。

`analyse --scope anchor` 只允许两种机械状态：(a) 四个 anchor first attempts 全部 terminal；(b) valid termination request，或某 anchor finish 带上述预注册 terminal reason 的 early terminal，此时允许 0–4 个 attempts。仅有 1–3 个正常 accepted bundles时命令必须拒绝。少于四个或任一无效时生成 `anchor-decision.json` 且 `main_enabled=false`。`analyse --scope complete` 必须重新验证同一 early-terminal predicate；其三条封闭 parent 规则为：preflight blocked 时无 parent且 source inventory 只含该 preflight/campaign；anchor early stop 时 parent 必须是 explicit anchor analysis；main common blocker、已冻结用户 termination 或硬上限在 fixed 前发生时 parent 必须是 explicit accepted anchor analysis，并把所需 case-analysis refs 纳入 source inventory；正常 fixed/adaptive 终止时 parent 必须是 explicit fixed analysis。所有 scope 都在 seed 中把固定 termination path 的状态冻结为 exact `FileRef` 或 `null`；尤其 complete 不能只靠“当时未读到文件”来暗示 absence。`analyse --scope fixed` 仅在 adaptive claim count=0 且基于 exact fresh final case roots 重算 common-blocker predicate 为 false 时允许；即使第二次共同定义失败发生在最后一个 mandatory finish 或最后一次 retry、因而没有下一 claim，也必须拒绝 fixed/selection 并转走 partial-main complete。首个 adaptive claim 后永久禁止重建 fixed analysis/selection。只有 complete analysis 可交给 `finalize`，由它生成带 report ID 的最终 stage decision。这样 preflight、partial anchor、partial main 和正常完成都能走同一 `analyse -> finalize -> verify` 终局，不伪造缺失 parent或事后重选。

### 0.11 Atomic claim、append-only events 和 recovery

`attempt_id` 为 `s1t-<four-digit-ordinal>-<two-digit-attempt-number>-<planned-id>`。Event ID 为 `s1e-<ordinal>-<kind>-<sha256(canonical payload without event_id)>`。所有 claim/spawn/finish event 用同目录 temp file + file `fsync` + `os.replace` + directory `fsync` 原子追加，从不改写/删除。

`PhaseParentRefs` 的完整 key set 为 `preflight_report,authorization,anchor_analysis_manifest,anchor_decision,fixed_analysis_manifest,adaptive_selection,case_analysis_manifests`。前六项类型为 `FileRef|null`，最后一项为按 case ID 排序且 ID 唯一的 `list[FileRef]`。Anchor 只允许前两项非 null且 list 为空；main 另要求 anchor manifest/decision，list 必须精确等于截至 claim 时所有“非 anchor、main d6 planned attempt 已有 terminal finish”的最新 fresh case-analysis manifests；adaptive 前六项全部非 null而 list 必须为空，因为 fixed manifest 已冻结最终 case roots。Main 的缺失、多余或 stale roots 在 claim/Popen 前拒绝；common-blocker reducer 的输入必须是这些 roots 加上所有尚无合法 root 的 partial-case terminal finish/validation-reason evidence，所以 root+partial 或两个 coarse/medium partial cases 命中同一 §0.6 key 时同样立即拒绝。Adaptive 不接收新 case roots，但每次 `run-next/retry` 必须在锁内从 fixed manifest 已绑定的 final case roots，加上截至当前 ledger tail 的 adaptive finish/bundle evidence，调用同一个 reducer；一旦两独立 case 显示同一 key，同样在下一 claim/Popen 前拒绝，包括拒绝原本 eligible 的 retry。`DirectoryRef` 的 exact key set 为 `relative_path`，采用与 FileRef 相同的 relative/no-symlink/no-escape 规则但不假装哈希目录；`PublishedBundleRef` 为 `directory:DirectoryRef,manifest:FileRef`。`RetryParentRefs` 的 exact key set 为 `attempt_id,claim_event,finish_event`，其中后两项均为 `FileRef`；first attempt 的 `retry_parent=null`，retry 必须逐字节验证该对象恰好引用同 planned ID 的前次 claim/finish，并从中证明输入、fingerprint 和 eligibility。Claim event 的完整 key set 为 `schema_version,kind="claim",campaign_id,ordinal,ledger_tail,attempt_id,planned_id,attempt_number,retry_parent,phase,authorization_id,authorization_sha256,phase_parent_refs,input_sha256,case_fingerprint,command,solver_source_sha256,campaign_code_commit,claimed_at_utc,event_id`，其中 `ledger_tail:FileRef|null`、`retry_parent:RetryParentRefs|null`。First claim 的 ledger tail 为 null；其余 claim 必须引用当时最高 ordinal 的前一 attempt finish event，逐 path/bytes/hash 验证且 ordinal 连续。这样 Finish→本 Claim、Claim→本 Spawn/Finish 构成完整 append-only 哈希链。runner 在 claim 前逐 ref 验证，event 将实际 ledger tail 和当次放行证据永久绑定；另一个 hash-valid re-analysis 或替换历史不能移植。它在 spawn 前写入，一经成功就永久占用一次 34 次预算。

每个 event 的固定相对路径为 `ledger/events/<event_id>.json`，所以任何后继 event 对前驱的引用都必须是可逐字节验证的 `FileRef`，不能只存裸 ID/hash。Spawn event 在 `Popen` 成功返回后立即原子追加，完整 key set 为 `schema_version,kind="spawn",campaign_id,ordinal,attempt_id,claim_event_id,claim_event_ref,pid,spawned_at_utc,event_id`，其中 `claim_event_ref:FileRef`。

Finish event 的完整 key set 为 `schema_version,kind="finish",campaign_id,ordinal,attempt_id,claim_event_id,claim_event_ref,spawn_event_ref,finished_at_utc,duration_s,outcome,process_started,exit_code,stdout,stderr,producer_status,bundle_status,published_bundle,quarantine_path,reason_code,event_id`。类型固定为：`claim_event_ref:FileRef`；`spawn_event_ref:FileRef|null`；`duration_s:finite-float>=0`；`process_started:true|false|null`；`exit_code:int|null`（无 confirmed process 时 null）；`stdout/stderr:FileRef`（即使为空也创建）；`producer_status:"accepted"|"rejected"|null`；`bundle_status:<§0.6 seven-value>|null`；`published_bundle:PublishedBundleRef|null`；`quarantine_path:DirectoryRef|null`；`reason_code:str|null`；`outcome:"completed"|"recovered-complete"|"failed"|"interrupted"`。正常 spawn event 令 process_started=true，`Popen` 前确定失败为 false，recovery 无 spawn event 且无法从完整 bundle 证明时为 null。published 与 quarantine 不能同时非 null；stdout/stderr 在 fingerprint 目录外的 attempt root 保存。Producer stdout 的原 `artifact_directory` 只是 staging provenance；os.replace 后该路径会失效，event 必须另存 final published reference。

除 materialize 尚无 campaign 可锁外，`preflight/authorize/terminate/run-next/retry/recover/analyse/finalize/verify` 的统一入口都必须先以 nonblocking exclusive 模式取得 `ledger/run.lock`，并持有到该命令完成；锁竞争一律 fail closed。取得锁后先检查固定 terminal authority：只有 `verify --report-root` 可继续，其余八个命令立即拒绝。这样 authorization、termination、analysis 和 terminal publication 不会与运行或彼此竞态。

Runner transaction 固定为：

1. nonblocking exclusive `fcntl.flock(ledger/run.lock)`，失败时不 spawn；
2. 锁内验证 lineage、preflight、authorization、阶段、顺序、retry eligibility 和三个 budget ceiling；
3. 原子写 claim，再用 `Popen(command, pass_fds=(lock_fd,), start_new_session=True)` 启动，立即原子写 spawn event，并转发 TERM/INT 到 child process group；
4. 捕获 stdout/stderr，严格验证 staging bundle，通过后才同文件系统 `os.replace(staging/<fingerprint>,bundles/<fingerprint>)`；
5. 原子写 finish，释放锁。

若有 claim 无 finish，全部 `run-next/retry/finalize` fail closed 为 `recovery-required`。`recover --attempt-id` 只在成功获取同一 exclusive lock 后运行：有完整有效 staging/published bundle 时不重跑而完成/确认 publication，写 `recovered-complete`；否则保留 staging 并写 `interrupted/failed`。Recovery 不退还 claim。最终同时报告 claim 数（solver-process 硬上界）、有 spawn/bundle 证据的 confirmed-start 数和 `process_started=null` 的 indeterminate 数；不得把 indeterminate 伪报为精确实际数。

`analyse` 在锁内验证阶段并冻结 ordered event/source inventory，随后只对这组 immutable refs 计算；`fixed` scope 只有全部 mandatory main terminal、retry sweep 已终止且锁内重算 common blocker 为 false 时才允许，`complete` scope 只有 §0.10 的终局条件成立时才允许。`finalize` 在锁内验证 complete parent、其 frozen ledger tail，以及固定 termination path 此刻的存在性/bytes/hash 与 `AnalysisSeed.termination_request` 完全一致；若 complete 后新建了 termination request，旧 parent 必须拒绝并要求新 complete analysis。`verify` 在锁内冻结 report audit inputs。不得一边 `run-next/retry` 一边生成门控分析或最终报告。

只有“缺失或不完整”的 main/adaptive attempt 可重试；完整但 `measurement-invalid` 不重试。同一 planned ID 最多一次重试，全 campaign 最多两次。`retry --planned-id` 只接受当前按原 planned order 排序的第一个 eligible failure，其他 ID 拒绝。Main retry 只有 26 个 mandatory main first attempts 全部有 terminal finish 后才允许；adaptive retry 只有 frozen selection 中全部 selected first attempts 有 terminal finish 后才允许。一个首次 main 失败后，`run-next main` 自动前进到下一个未尝试 planned ID；只有显式 retry 才重跑失败 ID。`analyse --scope fixed` 还要求不存在 eligible main retry，或全局 retry cap 已耗尽；fixed selection 记录 frozen ledger tail，adaptive runner 拒绝任何该 tail 之后出现的 main claim。首个 adaptive claim 出现后，所有 main retry 永久拒绝。

### 0.12 无哈希环与最终 decision

- Campaign seed 排除 campaign manifest；analysis seed 排除 analysis outputs/manifest；report seed 排除 report outputs。
- Hash DAG 固定为 payload/decision → `artifact-inventory.csv` → `campaign-file-manifest.json` → `report-manifest.json` → `terminal-authority.json`。`artifact-inventory.csv` 排除自身、两个 manifest 和 authority；`campaign-file-manifest.json` 哈希 payload/decision/artifact inventory 及 campaign 外部证据，但排除自身、report manifest 和 authority；`report-manifest.json` 哈希 report root 中此前所有文件，排除自身与 authority。Decision 不反向引用任何 manifest hash；terminal authority 最后单向引用 report manifest/decision，二者都不反向列它。
- Event ID 的 seed 排除 event ID；所有 parent 同时存 explicit relative path、bytes、SHA-256，禁止 reciprocal reference。

`next-stage-decision.json` 的完整 key set 为 `schema_version,kind,campaign_id,report_id,analysis_id,created_at_utc,decision,blocker_reason,case_conclusions,budget,evidence,recommendation_only=true,s2_authorized=false,decision_id`。`case_conclusions` 恰含七个按 case ID 排序的对象，每项 exact keys 为 `case_id,conclusion,reason,evidence_level`；未运行/证据不足的 `conclusion` 与 `evidence_level` 为 null，reason 明写未运行原因，不造状态。budget 同时保存 claims `<=34`、confirmed_process_starts `<=claims`、indeterminate_process_starts、retries `<=2`、adaptive `<=2`。`decision_id="s1dec-"+sha256(canonical_json_bytes(payload_without_id))`。

同一 atomic report directory 内最后生成的 `terminal-authority.json` 完整 key set 为 `schema_version=1,kind="progressive-s1-terminal-authority",campaign_id,analysis_id,analysis_manifest:FileRef,report_id,report_manifest:FileRef,decision:FileRef,created_at_utc,authority_id`，ID 对排除自身的 canonical payload 做 SHA-256。固定目录 `reports/authoritative/` 的出现就是机械终止门；除纯只读 `verify --report-root` 外，所有针对该 campaign 的命令（preflight/authorize/terminate/run-next/retry/recover/analyse/finalize）在任何其他验证前都必须拒绝，不能新增 analysis 或使 campaign-file-manifest 过时。Finalizer 在持有 `ledger/run.lock`、确认 terminal complete analysis、无 unfinished claim 且固定目标不存在后，依次冻结 report payload→inventories/manifests→terminal authority，再原子发布整个目录；因此 report、decision 和 terminal authority 同时可见。`verify` 单独验证 authority 的 refs/hash，并要求相对 report-manifest inventory 的未列文件集合恰为 `{report-manifest.json,terminal-authority.json}`，不得把 authority 塞回任何被它引用的 inventory。

终局后若只读 audit 发现报告/分析错误，不修改本 campaign。按规格 §18，必须先取得用户对“0 次 solver”的独立 correction task 批准，再 materialize 新 report-correction campaign，显式引用本 terminal authority、complete analysis、raw bundles 和 error record；原报告继续保留且原 campaign 永远不重开。该 correction workflow 不在本 S1 实施任务的默认授权内。

---

## 文件结构

实施分支只新增下列仓库文件：

```text
cases/research/progressive_s1/
  rectangle-anchor.json
  circle-equal-area.json
  ellipse-equal-area-ar2p2.json
  trapezoid-equal-area.json
  slot-g0p10.json
  ridge-equal-area.json
  hybrid-disconnected-g0p10.json
scripts/
  progressive_s1_contract.py
  progressive_s1_analysis.py
  run_progressive_s1_cross_sections.py
tests/maxwell_modes/
  test_progressive_s1_contract.py
  test_progressive_s1_analysis.py
  test_progressive_s1_campaign.py
```

职责边界：

- `progressive_s1_contract.py`：所有冻结常量、case/level/invocation materialization、fingerprint、预算和 lineage；不运行 solver。
- `progressive_s1_analysis.py`：只读 bundle 校验、Poynting evidence、插值、phase-fixed overlap、mode tracking、drift gates、case classification 和 adaptive selection；不运行 solver。
- `run_progressive_s1_cross_sections.py`：`materialize/preflight/authorize/terminate/run-next/retry/recover/analyse/finalize/verify` CLI、subprocess、attempt staging、append-only ledger 和报告发布；不包含 Maxwell 方程实现。

永久结果目录结构固定为：

```text
progressive-s1-cross-sections/
  <campaign-id>/
    frozen-inputs/
    preflight/authoritative/
    attempts/<attempt-id>/
    bundles/<case-fingerprint>/
    ledger/events/
    analyses/<analysis-id>/
    reports/authoritative/
    campaign-manifest.json
    case-matrix.json
    invocation-plan.json
```

最终 CSV、plots、field atlas、中文报告、decision、terminal authority 和 file manifest 位于单次原子发布的不可变 `reports/authoritative/`；content-addressed `report_id` 在 manifest 中。每次只读重分析位于新的 `analyses/<analysis-id>/`。不得用 mtime、glob 的“最后一个”或 mutable symlink 选择它们，所有 parent 都由路径和 SHA-256 显式引用。

CLI 命令合同固定为：

```text
materialize --output-root ROOT --spec-path SPEC --plan-path PLAN
preflight   --campaign-root CAMPAIGN_ROOT
authorize   --campaign-root CAMPAIGN_ROOT --preflight-root PREFLIGHT_ROOT --stage {anchor,main} --message-file UTF8_FILE --max-new-claims N [--anchor-analysis-root ANALYSIS_ROOT]
terminate   --campaign-root CAMPAIGN_ROOT --preflight-root PREFLIGHT_ROOT --message-file UTF8_FILE
run-next    --campaign-root CAMPAIGN_ROOT --phase {anchor,main,adaptive} --authorization AUTH_JSON [--anchor-analysis-root ANALYSIS_ROOT] [--case-analysis-root ANALYSIS_ROOT] [--selection-path SELECTION_JSON]
retry       --campaign-root CAMPAIGN_ROOT --planned-id PLANNED_ID --authorization AUTH_JSON [--anchor-analysis-root ANALYSIS_ROOT] [--case-analysis-root ANALYSIS_ROOT] [--selection-path SELECTION_JSON]
recover     --campaign-root CAMPAIGN_ROOT --attempt-id ATTEMPT_ID
analyse     --campaign-root CAMPAIGN_ROOT --preflight-root PREFLIGHT_ROOT --scope {anchor,case,fixed,complete} [--case-id CASE_ID] [--parent-analysis-root ANALYSIS_ROOT] [--case-analysis-root ANALYSIS_ROOT]
finalize    --campaign-root CAMPAIGN_ROOT --analysis-root ANALYSIS_ROOT
verify      --campaign-root CAMPAIGN_ROOT --report-root REPORT_ROOT
```

`materialize/preflight/authorize/terminate/analyse/finalize` stdout 分别只输出新 campaign root/preflight root/authorization path/termination path/analysis root/report root 的绝对路径；`run-next` 每次最多启动一个 eigensolve。`analyse` 只读显式冻结的 manifest、指定 preflight、authorization、termination、ledger、bundles、background evidence、selection 与分析 parents；`finalize/verify` 只读显式 parent。`scope=case` 当且仅当有 `--case-id`。Repeatable `--case-analysis-root` 只在 main `run-next/retry`、`analyse fixed` 和 partial-main branch 的 `analyse complete` 上使用，必须按 case ID 排序且 ID 不重复，精确覆盖每个“main phase、非 anchor、d6 planned attempt 已有 terminal finish event”的 case 最新/fresh analysis；fixed-parent normal/adaptive `analyse complete` 的 case-root list 必须为空，因为 fixed manifest 已冻结它们。Fresh 表示该 manifest source inventory 包含此 case 截至当前 ledger tail 的全部 finish events。缺一、多一或 stale 在 `Popen` 前拒绝，并用 §0.6 reducer 对 roots 加 partial evidence 判断公共 blocker；rectangle 的 d6 evidence 只由 required anchor parent 承载。只运行到 coarse/medium/fine 的 partial main case不需要也不允许 case root，其 evidence 由 ledger/finish 直接冻结与判定。Adaptive phase 禁止 case-root 参数，因为 fixed manifest 已绑定最终 roots；其 common-blocker check 使用该 frozen set 与当前 adaptive immutable events/bundles。Main 必须带 `--anchor-analysis-root`；adaptive 另必须带 `--selection-path`。所有命令在执行前验证显式路径，不自行搜索“最新”campaign、preflight、authorization、analysis 或 report；固定 termination/terminal-authority paths 只作 fail-closed gates。

最终 report table contract 固定如下：

| 文件 | 每行粒度 | 必需列 |
|---|---|---|
| `results-index.csv` | solver invocation attempt | `ordinal,attempt_id,planned_id,retry_parent,case_id,level_id,evidence_role,evidence_level,input_sha256,case_fingerprint,raw_manifest_sha256,producer_status,attempt_state,bundle_status,case_conclusion,exit_code,duration_s,bundle_path` |
| `mode-metrics.csv` | invocation × tracked mode | `case_id,level_id,track_id,cluster_id,raw_mode_index,bound,re_neff,im_neff,re_beta_per_um,im_beta_per_um,effective_area_um2,confinement,te_fraction,metric_basis,power_w,power_error,eigenpair_residual,fields_sha256` |
| `convergence-summary.csv` | case × track × mesh comparison | `case_id,track_id,left_level,right_level,delta_neff,field_overlap,phase_rotation_rad,effective_area_relative_drift,confinement_drift,te_fraction_drift,gate_pass` |
| `sensitivity-summary.csv` | case × track × domain/order/adaptive comparison | 同 convergence 列，另加 `comparison_kind,not_applicable_reason` |
| `rejection-ledger.csv` | failed gate/status | `scope,case_id,planned_id,track_id,status,gate,observed,operator,threshold,reason,metrics_still_usable` |
| `artifact-inventory.csv` | report-visible artifact | `relative_path,bytes,sha256,physical_role,parent_manifest_path,parent_manifest_sha256` |
| `background-evidence.csv` | read-only background item | `role,absolute_path,sha256,source_commit,usage_limit,availability_note` |

`qualification-evidence.json` 保存完整未四舍五入 gate records、area audit、mode assignments、lineage 和 decision inputs；CSV/图只作为它的可读投影。

Python 公开数据合同固定为：

```python
@dataclass(frozen=True)
class ModeEvidence:
    raw_mode_index: int
    n_eff: complex
    beta_per_um: complex
    bound: bool
    effective_area_um2: float
    confinement: float
    te_fraction: float
    power_w: float
    power_error: float
    eigenpair_residual: float

@dataclass(frozen=True)
class CanonicalMetricEvidence:
    cluster_id: str
    canonical_index: int
    unique: bool
    tau_raw: float | None
    generalized_residual: float | None
    effective_area_um2: float | None
    confinement: float | None
    te_fraction: float | None
    reason_code: str | None

@dataclass(frozen=True)
class BundleEvidence:
    case_id: str
    level_id: str
    bundle_path: Path
    case_fingerprint: str
    manifest_sha256: str
    input_record: Mapping[str, object]
    environment_record: Mapping[str, object]
    modes: Sequence[ModeEvidence]
    x_um: np.ndarray
    y_um: np.ndarray
    fields: Mapping[tuple[int, str], np.ndarray]
    bundle_status: str
    reason_codes: Sequence[str]

@dataclass(frozen=True)
class AssignmentEvidence:
    left_ids: Sequence[int]
    right_ids: Sequence[int]
    overlap_161: float
    overlap_81: float
    phase_rotation_rad: float | None
    cluster_id: str | None
    unmatched: bool
    reason_code: str | None

@dataclass(frozen=True)
class GateRecord:
    case_id: str
    track_id: str
    comparison_kind: str
    left_level: str
    right_level: str
    metric: str
    observed: float | None
    operator: str
    threshold: float
    passed: bool
    reason_code: str

@dataclass(frozen=True)
class CommonFailureEvidence:
    case_id: str
    common_failure_key: str
    triggering_reason_codes: Sequence[str]
    source_refs: Sequence[Mapping[str, object]]
```

`ModeEvidence` 的三个 scalar metrics 始终是 producer raw finite floats；它不承载旋转后的 canonical individual。后者只使用 `CanonicalMetricEvidence`，当 D/`tau`/residual/gap 门失败时三个 metric 与不适用 scalar 都为 `None`，序列化为 JSON `null`/CSV empty。Gram、X、SVD 和 canonical basis 只用 §0.9 `ArrayRef` 保存。

Core signatures are `validate_bundle(path: Path, expected: InvocationSpec, expected_producer_environment: Mapping[str,object]) -> BundleEvidence`, `sampled_poynting_evidence(bundle: BundleEvidence) -> Mapping[int, object]`, `power_overlap(left: object, right: object, grid_points: Literal[81,161]) -> object`, `track_adjacent_modes(left: BundleEvidence, right: BundleEvidence) -> Sequence[AssignmentEvidence]`, `build_mode_tracks(bundles: Sequence[BundleEvidence]) -> object`, `compare_tracks(tracks: object, comparison_kind: str, left_level: str, right_level: str) -> Sequence[GateRecord]`, `classify_case(case_id: str, gates: Sequence[GateRecord], bundle_states: Mapping[str,str]) -> tuple[str|None,str,str|None]` (conclusion, reason, evidence level), `common_failure_evidence(case_id: str, reason_records: Sequence[Mapping[str,object]]) -> Sequence[CommonFailureEvidence]`, `reduce_common_blocker(records: Sequence[CommonFailureEvidence]) -> str|None`, `select_adaptive_specs(case_records: Sequence[Mapping[str,object]]) -> object`, `decide_stage(case_records: Sequence[Mapping[str,object]], audit_valid: bool) -> object`, `count_claim_events(events: Sequence[Mapping[str,object]]) -> int`, and `count_retry_claims(events: Sequence[Mapping[str,object]]) -> int`. Every runner/recover/analyse/finalize/verify validation call must obtain that mapping from the hash-verified accepted preflight, never the current auditor host. Null `GateRecord.observed` is allowed only for a named unmeasurable condition such as canonical zero-denominator; operator/threshold/reason remain explicit. JSON serialization must use the single complex/array encoding in §0.9; it must not pickle these dataclasses.

---

### Task 1: 建立稳定源码隔离工作树

**Files:**
- Read only: stable commit `ae5606ad4bdc2be508ae649107e0a501627cafa8`
- Do not modify: current `/home/guoba/projects/summer-research/.worktrees/maxwell-solver`

**Interfaces:**
- Consumes: clean stable Git object and shared `/home/guoba/projects/summer-research/.environments/maxwell-2d`
- Produces: clean `feature/progressive-s1` implementation worktree whose solver files are byte-identical to stable commit

- [ ] **Step 1: Use the required worktree skill**

Invoke `superpowers:using-git-worktrees`, create a new branch from the exact stable commit, and select a new sibling worktree such as `/home/guoba/projects/summer-research/.worktrees/progressive-s1`.

- [ ] **Step 2: Verify the immutable solver baseline**

Run:

```bash
git rev-parse HEAD
git status --short
git diff --exit-code ae5606ad4bdc2be508ae649107e0a501627cafa8 -- bin/notes7-modes notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes notes/07_photon_modes_waveguides_and_loss/experiments/common/fem_geometry.py notes/07_photon_modes_waveguides_and_loss/experiments/common/fem_modes.py notes/07_photon_modes_waveguides_and_loss/experiments/common/modal_analysis.py notes/07_photon_modes_waveguides_and_loss/experiments/common/paths.py notes/07_photon_modes_waveguides_and_loss/experiments/common/photon_sources.py
```

Expected: first command prints `ae5606ad4bdc2be508ae649107e0a501627cafa8`; status is empty; diff exits 0.

- [ ] **Step 3: Bind the shared locked environment without reinstalling**

If the new worktree has no `.environments`, create only the same repository-local symlink used by the existing worktrees:

```bash
ln -s ../../.environments .environments
.environments/maxwell-2d/bin/python --version
```

Expected: Python 3.12 and no dependency installation.

### Task 2: Preregister the seven exact S1 cases

**Files:**
- Create: `cases/research/progressive_s1/rectangle-anchor.json`
- Create: `cases/research/progressive_s1/circle-equal-area.json`
- Create: `cases/research/progressive_s1/ellipse-equal-area-ar2p2.json`
- Create: `cases/research/progressive_s1/trapezoid-equal-area.json`
- Create: `cases/research/progressive_s1/slot-g0p10.json`
- Create: `cases/research/progressive_s1/ridge-equal-area.json`
- Create: `cases/research/progressive_s1/hybrid-disconnected-g0p10.json`
- Create: `tests/maxwell_modes/test_progressive_s1_contract.py`

**Interfaces:**
- Consumes: stable schema version 1 and the exact geometry table in §0.1
- Produces: seven explicit coarse-level JSON records accepted by `notes7-modes check`

- [ ] **Step 1: Write a failing exact-case test**

Add tests that load all seven records and assert this common solver record exactly:

```python
EXPECTED_SOLVER = {
    "backend": "femwell",
    "profile": "production",
    "mode_count": 8,
    "mesh_order": 1,
    "mesh_size": {"value": 0.10, "unit": "um"},
    "cladding_mesh_size": {"value": 0.20, "unit": "um"},
    "domain_width": {"value": 4.0, "unit": "um"},
    "domain_height": {"value": 4.0, "unit": "um"},
    "effective_index_guess": 1.7,
    "field_grid_points": 161,
}
```

The same test must assert `wavelength=1.55 um`, indices `2.0/1.44`, the seven exact case IDs/geometries, `outputs={"fields": True, "mesh": True}`, and `reference is None` for all seven producer inputs. The old rectangle value `1.5129597347474169 ± 0.003` belongs only to the campaign comparison contract, so a coarse/medium producer cannot reject itself against a fine-grid historical reference.

- [ ] **Step 2: Run the test and verify that missing files fail**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_contract.py -v
```

Expected: FAIL because the seven case files do not exist.

- [ ] **Step 3: Create `rectangle-anchor.json` and `circle-equal-area.json`**

Use the common record, §0.1 lengths and `reference: null`; run `test_progressive_s1_contract.py -k "rectangle or circle"` and require those two cases to pass while the remaining missing-case assertions still fail.

- [ ] **Step 4: Create `ellipse-equal-area-ar2p2.json` and `trapezoid-equal-area.json`**

The trapezoid must include `"vertex_unit": "um"`. Run the focused test with `-k "ellipse or trapezoid"` and require these two records to pass.

- [ ] **Step 5: Create `slot-g0p10.json` and `ridge-equal-area.json`**

Use only stable schema fields and quantity objects. Run the focused test with `-k "slot or ridge"` and require both records to pass.

- [ ] **Step 6: Create `hybrid-disconnected-g0p10.json`**

Region order is `rectangle_core`, then `circle_core`; both have `refractive_index=2.0`, while top-level materials contains only `cladding_refractive_index=1.44`. Keep connectivity/area annotations out of the producer input. Run the focused test with `-k hybrid` and require it to pass. Tests compare parsed/materialized numerical values and canonical fingerprints, never raw JSON spellings such as `-0.40` versus `-0.4`.

- [ ] **Step 7: Add area and producer geometry assertions**

The test must call `load_case` and `build_regions`, then assert:

```python
assert abs(sum(p.area for p in regions.polygons.values()) - 0.198) / 0.198 <= 0.001
assert domain.contains(unary_union(tuple(regions.polygons.values())))
assert abs(regions.polygons["rectangle_core"].distance(regions.polygons["circle_core"]) - 0.10) <= 1e-12
```

Apply the distance assertion only to hybrid, and assert the producer-generated slot gap separately.

- [ ] **Step 8: Run tests and all seven read-only checks**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_contract.py -v
bin/notes7-modes check cases/research/progressive_s1/rectangle-anchor.json
bin/notes7-modes check cases/research/progressive_s1/circle-equal-area.json
bin/notes7-modes check cases/research/progressive_s1/ellipse-equal-area-ar2p2.json
bin/notes7-modes check cases/research/progressive_s1/trapezoid-equal-area.json
bin/notes7-modes check cases/research/progressive_s1/slot-g0p10.json
bin/notes7-modes check cases/research/progressive_s1/ridge-equal-area.json
bin/notes7-modes check cases/research/progressive_s1/hybrid-disconnected-g0p10.json
```

Expected: pytest PASS; every check exits 0 with `status=valid`; no mesh or bundle is created.

- [ ] **Step 9: Commit the preregistered cases**

```bash
git add cases/research/progressive_s1 tests/maxwell_modes/test_progressive_s1_contract.py
git commit -m "test: preregister S1 cross-section cases"
```

### Task 3: Freeze the invocation matrix, fingerprints, and budget

**Files:**
- Create: `scripts/progressive_s1_contract.py`
- Modify: `tests/maxwell_modes/test_progressive_s1_contract.py`

**Interfaces:**
- Produces: `NumericLevel`, `InvocationSpec`, `materialize_case`, `mandatory_plan`, `adaptive_spec`, `solver_source_identity`
- Consumed by: preflight, runner, analysis, reporting

- [ ] **Step 1: Write failing matrix and budget tests**

Tests must require these public interfaces:

```python
@dataclass(frozen=True)
class NumericLevel:
    level_id: str
    core_mesh_um: float
    cladding_mesh_um: float
    domain_um: float
    field_grid_points: int
    mesh_order: int

@dataclass(frozen=True)
class InvocationSpec:
    planned_id: str
    case_id: str
    phase: str
    level: NumericLevel

def materialize_case(base_record: Mapping[str, object], level: NumericLevel) -> dict[str, object]:
    record = deepcopy(dict(base_record))
    record["solver"].update({
        "mesh_size": {"value": level.core_mesh_um, "unit": "um"},
        "cladding_mesh_size": {"value": level.cladding_mesh_um, "unit": "um"},
        "domain_width": {"value": level.domain_um, "unit": "um"},
        "domain_height": {"value": level.domain_um, "unit": "um"},
        "field_grid_points": level.field_grid_points,
        "mesh_order": level.mesh_order,
    })
    return validate_case(record).materialized_record()

def mandatory_plan(project_root: Path) -> Sequence[InvocationSpec]:
    plan = [
        InvocationSpec(f"{case_id}--{level.level_id}", case_id, "anchor" if case_id == CASE_IDS[0] else "main", level)
        for case_id in CASE_IDS
        for level in (M1_COARSE, M1_MEDIUM, M1_FINE, D6_FINE)
    ]
    plan.extend((
        InvocationSpec("s1-slot-g0p10--o2-fine", "s1-slot-g0p10", "main", O2_FINE),
        InvocationSpec("s1-ridge-equal-area--o2-fine", "s1-ridge-equal-area", "main", O2_FINE),
    ))
    return tuple(plan)

def adaptive_spec(case_id: str, kind: Literal["mesh", "domain"]) -> InvocationSpec:
    level = M1_ULTRAFINE if kind == "mesh" else D8_FINE
    return InvocationSpec(f"{case_id}--{level.level_id}", case_id, "adaptive", level)
```

Assert 30 unique mandatory fingerprints, first four rectangle levels in the declared order, final two order checks, and exact arithmetic `30+2+2=34`.

- [ ] **Step 2: Run the test and verify missing interfaces fail**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_contract.py -k "matrix or budget or fingerprint" -v
```

Expected: collection/import failure naming missing `scripts.progressive_s1_contract` interfaces.

- [ ] **Step 3: Implement only deterministic materialization and identity helpers**

Use `validate_case(record).materialized_record()` and stable `case_fingerprint`; do not reproduce either algorithm. Add constants:

```python
SOLVER_BASELINE_COMMIT = "ae5606ad4bdc2be508ae649107e0a501627cafa8"
LOCK_SHA256 = "5f4f42697ae09fd29f9d3b377bd1521658fe1808bf770f3f6f50a362d54bc98a"
SOLVER_SOURCE_DIGEST = "54c126f547966b4a5b407849c54ad070e6ce3f863786771c252e981aa9a34926"
MANDATORY_LIMIT = 30
ADAPTIVE_LIMIT = 2
RETRY_LIMIT = 2
HARD_LIMIT = 34
```

The solver-source list must contain the launcher, all eight `maxwell_modes` Python files, `experiments/__init__.py`, `common/__init__.py`, and the five shared closure files named in Task 1.

- [ ] **Step 4: Add adaptive-template and no-hidden-variation tests**

For every mandatory and possible adaptive record, compare canonical JSON after deleting only the five independent numerical keys (`mesh_size`、`cladding_mesh_size`、`domain_width`、`domain_height`、`mesh_order`) and the derived `field_grid_points`. All physical geometry/material/wavelength/output fields must be identical within a case, and every record must satisfy `field_grid_points == 40*domain_um+1`.

- [ ] **Step 5: Run the contract tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_contract.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit the contract**

```bash
git add scripts/progressive_s1_contract.py tests/maxwell_modes/test_progressive_s1_contract.py
git commit -m "feat: freeze S1 invocation matrix and budget"
```

### Task 4: Implement the zero-simulation preflight and lineage freeze

**Files:**
- Create: `scripts/run_progressive_s1_cross_sections.py`
- Create: `scripts/progressive_s1_analysis.py` as an importable, non-stub runtime-identity/encoding module; Task 5 expands it
- Create: `tests/maxwell_modes/test_progressive_s1_campaign.py`

**Interfaces:**
- Consumes: Task 3 contract
- Produces: `materialize_campaign(output_root: Path, spec_path: Path, plan_path: Path) -> Path`, `run_preflight(campaign_root: Path) -> Path`, CLI subcommands `materialize` and `preflight`; returned path is the immutable preflight root

- [ ] **Step 1: Write failing preflight tests with a fake subprocess runner**

Cover:

- all seven capability kinds and six advertised outputs are required;
- mesh, power error and eigen residual are not claimed from capabilities;
- exactly seven base `check` commands are invoked;
- all 30 mandatory and 14 adaptive templates pass independent area/bounds/domain/numeric-field validation;
- stable commit, clean solver diff, full lock path/hash, source digest, old 1C/triangle/uniform-pair/S0/literature hashes, spec hash and campaign code hashes enter `campaign-manifest.json` with exact FileRef/SourceRef roles and boundary checks;
- campaign seed uses exactly §0.9, excludes the derived ID/root/manifest, and produces a deterministic oracle under a frozen timestamp-free seed;
- producer environment exact six-package map and the separate analysis SciPy version match §0.8;
- exact `PreflightSeed/PreflightAuthority` schemas, both `status=accepted` and `status=blocked`, canonical partial geometry/lineage failure evidence with expected versus actual environment, consistent null/non-null `blocker_reason`, and `solver_invocations=0`;
- campaign manifest bytes never change; atomic directory publication exposes report and authority together, the first published authority is exclusive, a blocked first preflight permanently rejects rerun/authorize, and an injected pre-rename crash leaves only an external unreferenced quarantine before a permitted fresh attempt.

- [ ] **Step 2: Run the test and verify failure**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -v
```

Expected: FAIL because the CLI/preflight is absent.

- [ ] **Step 3: Establish all three runtime files and implement immutable materialization**

First create `progressive_s1_analysis.py` with only the real canonical complex/ArrayRef encode/decode and reference-validation primitives already specified in §0.9—no empty or exception-only stub—so the fixed three-file runtime inventory exists. Then `materialize_campaign` takes explicit read-only `spec_path` and `plan_path`, computes a campaign ID from the canonical manifest seed and refuses an existing ID. It writes fully materialized exact inputs, `case-matrix.json`, `invocation-plan.json`, `solver-source-inventory.json`, `background-source-inventory.json`, approved spec and this plan into an external same-filesystem temp root; it then writes the manifest with the already known final root, fsyncs everything, and atomically renames the entire tree to `output_root/<campaign-id>/`. The manifest contains hypotheses, gates, comparison pairs, state vocabulary, exact campaign root, source/campaign commits and the `30+2+2=34` budget. Injected pre/post-rename crashes must prove no half-published campaign is accepted.

- [ ] **Step 4: Implement read-only capability/check and independent geometry audit**

Invoke the stable launcher as subprocess for `capabilities` and the seven `check` commands, capture exact `CommandEvidence`, and separately use `build_regions` plus Shapely to compute every exact `GeometryAuditEntry`. Under the campaign flock, write one content-addressed report and the exclusive fixed authority without changing `campaign-manifest.json`. Do not import `workflow` in either `materialize` or `preflight`.

- [ ] **Step 5: Implement fail-closed lineage checks**

Require clean campaign code, empty diff from stable baseline for every solver-source file, exact source aggregate, exact lock hash, exact old 1C hash, and `.environments/maxwell-2d/bin/python`. Campaign-level manifest supplies lineage because the frozen producer bundle manifest does not contain commit or lock identity.

- [ ] **Step 6: Run all preflight tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -v
```

Expected: PASS with a fake subprocess runner and zero eigensolves.

- [ ] **Step 7: Commit preflight**

```bash
git add scripts/progressive_s1_analysis.py scripts/run_progressive_s1_cross_sections.py tests/maxwell_modes/test_progressive_s1_campaign.py
git commit -m "feat: add zero-solve S1 campaign preflight"
```

### Task 5: Validate immutable bundles and Poynting evidence

**Files:**
- Modify: `scripts/progressive_s1_analysis.py`
- Create: `tests/maxwell_modes/test_progressive_s1_analysis.py`

**Interfaces:**
- Produces: `BundleEvidence`, `validate_bundle`, `sampled_poynting_evidence`
- Consumed by: mode matching, runner publication, final audit

- [ ] **Step 1: Write a synthetic valid-bundle fixture and failing validator tests**

The fixture must contain exactly:

```text
input.json environment.json mesh.msh fields.npz result.json solver.log manifest.json
```

Test missing files, extra files, byte/hash mismatch, wrong fingerprint, noncanonical input, wrong case ID, wrong exact producer environment key/package/backend/platform bytes, mode count other than 8, missing field components, noncomplex/wrong-shape/nonfinite fields, nonpositive mesh size and mismatched mode indices. Explicitly freeze synthetic preflight platform `P1`, set the validator host to `P2`, and require a bundle recording `P1` to pass while one recording `P2` fails；this proves validation uses the argument rather than current runtime. The exact NPZ key contract is `x_um`, `y_um`, plus six `mode_{mode_index}_{component}_{unit}` arrays for every result mode: E components end in `v_per_m`, H components in `a_per_m`. The producer manifest inventories the other six payload files but intentionally does not inventory itself; the validator must special-case only this manifest-self exclusion.

- [ ] **Step 2: Run the validator tests and verify failure**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_analysis.py -k "bundle or poynting" -v
```

Expected: missing `BundleEvidence`/validator/Poynting interfaces in the importable analysis module.

- [ ] **Step 3: Implement the strict validator**

Read NPZ with `allow_pickle=False`. Reject symlinks. Require `x_um/y_um` to be finite 1-D float arrays whose length is `field_grid_points` and whose values equal `np.linspace(-0.499*domain_size,+0.499*domain_size,count)` within `rtol=0,atol=1e-14`; also require coverage of `[-1.9,1.9]`. Require every field shape equal to `(count,count)`, all six complex arrays for every result mode, positive triangle count/material cells, finite exact result fields, exact producer manifest hashes and no unlisted payload. Compare the entire environment object to the explicit hash-verified accepted-preflight mapping; do not consult the current host for producer-platform truth. Freeze the producer layout: field shape axis 0 is `y_um`, axis 1 is `x_um`, because it uses default `np.meshgrid(x, y)` before reshape. Return evidence without modifying the bundle.

- [ ] **Step 4: Implement sampled longitudinal Poynting evidence**

For each mode compute:

```python
sz_w_per_m2 = 0.5 * np.real(ex * np.conj(hy) - ey * np.conj(hx))
sampled_power_w = np.trapezoid(np.trapezoid(sz_w_per_m2, x=x_m, axis=1), x=y_m, axis=0)
```

Convert native axes from um to metres, integrate on the full native and every-second-point nested grids, and save both powers, producer `power_w`/`power_error` and relative differences. Apply the exact 2% producer-reconciliation and 1% nested-quadrature gates from §0.3 only to bound/cutoff conclusion modes; preserve all other modes as diagnostics.

- [ ] **Step 5: Run bundle/Poynting tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_analysis.py -k "bundle or poynting" -v
```

Expected: PASS.

- [ ] **Step 6: Commit bundle auditing**

```bash
git add scripts/progressive_s1_analysis.py tests/maxwell_modes/test_progressive_s1_analysis.py
git commit -m "feat: audit S1 mode bundles and power evidence"
```

### Task 6: Implement phase-fixed overlap and global mode tracking

**Files:**
- Modify: `scripts/progressive_s1_analysis.py`
- Modify: `tests/maxwell_modes/test_progressive_s1_analysis.py`

**Interfaces:**
- Produces: `power_overlap`, `track_adjacent_modes`, `build_mode_tracks`
- Consumes: validated `BundleEvidence`

- [ ] **Step 1: Write failing phase, interpolation and permutation tests**

Create asymmetric analytic synthetic E/H arrays on 4, 6 and 8 um grids. Assert identical fields give overlap 1 on both 161/81 grids; multiplication by `exp(0.731j)` preserves overlap and recovers `-0.731` phase rotation; a permuted nondegenerate candidate is restored. Test real-edge scores immediately below/equal/above the strict `0.5` dummy boundary, maximum-weight ties with the exact lexicographic rule, best/second margin exactly `1e-3`, the three-point `a-b,b-c<=1e-4<a-c` longest-prefix partition, an ambiguity that lacks a same-dimension cluster, and a valid cluster pairing; interpolation uses only `[-1.9,1.9]^2`; deliberate x/y transposition fails. Add a two-mode subspace rotated by a nontrivial unitary matrix and require `sigma_min=1` instead of individual ambiguity failure; test raw `sigma` at `1+1e-6` and the next representable larger value; add dimension mismatch, ill-conditioned Gram, non-Hermitian roundoff, D non-SPD/condition overflow, `tau` range, generalized-residual including both zero-denominator branches, nonunique TE basis, eigensolver-column permutation/phase invariance, 161↔81 endpoint canonical pairing, stable cross-level canonical individuals and a case with stable subspace/scalars but canonical individual overlap below `0.98`. Assert every complex scalar and `<c16>/<f8` ArrayRef round-trips with exact bytes/hash and no pickle.

- [ ] **Step 2: Run the focused tests and verify failure**

Run:

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_analysis.py -k "overlap or tracking" -v
```

Expected: missing overlap/tracking interfaces.

- [ ] **Step 3: Implement the exact §0.3 formula**

Use real/imaginary `RegularGridInterpolator` with source axes exactly `(y_um, x_um)` and query points exactly `(y, x)`, then `numpy.trapezoid`, raw-overlap overshoot checks and `scipy.optimize.linear_sum_assignment`. Implement the exact cluster/Gram-whitening/SVD/bottleneck/canonical-TE rules in §0.3. Persist both common-grid overlap matrices, full 8×8 raw matrices, dummy assignments, phase rotations, ambiguity margins, cluster Gram/X/SVD/canonical records and track IDs; never replace them with raw mode indices.

- [ ] **Step 4: Run all overlap/tracking tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_analysis.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit mode tracking**

```bash
git add scripts/progressive_s1_analysis.py tests/maxwell_modes/test_progressive_s1_analysis.py
git commit -m "feat: track S1 modes by phase-fixed field overlap"
```

### Task 7: Implement drift gates, status mapping, and adaptive selection

**Files:**
- Modify: `scripts/progressive_s1_analysis.py`
- Modify: `tests/maxwell_modes/test_progressive_s1_analysis.py`

**Interfaces:**
- Produces: `compare_tracks`, `classify_case`, `common_failure_evidence`, `reduce_common_blocker`, `select_adaptive_specs`, `decide_stage`
- Consumed by: runner `analyse/finalize`

- [ ] **Step 1: Write one boundary test per exact threshold**

For every gate, test equality passes and the next representable larger violation fails. Add cases for all formal/final pairs, valid search-window no-bound → unsupported, no-bound combined with residual/power/overlap invalidity → measurement-invalid, mesh/domain/order bound crossing with exact adaptive/final status behavior, near-cutoff and exact-cutoff score with finite `1e12` cap, partial returned-bound-track instability, stable degenerate subspace but nonunique individual metrics, Hermitian/SPD/condition/`tau`/generalized-residual canonical failures, every branch of the four hypothesis truth tables, exact common-d6 H-shape envelope including superseded failed pairs, common-d6 returned-count-only H-window-topology, order/domain sensitivity, anchor mismatch, every seven-value status, more than two adaptive candidates, excluded unrescuable cases and score/case-ID ties. Exhaust the exact §0.6 common-failure mapping: each whitelisted reason produces its fixed key, every explicitly excluded numerical/process/physics reason produces none, repeated attempts in one case count once, two distinct cases with one key block, and simultaneous keys obey the frozen ordinal/key tie-break.

- [ ] **Step 2: Write budget and stop-state tests**

Require:

```python
assert count_claim_events(events) <= 34
assert count_retry_claims(events) <= 2
assert len(selected_adaptive) <= 2
assert not any(event.is_retry for event in anchor_events)
```

Test two independent cases carrying the same non-null frozen `common_failure_key` produce stage `blocked`, while two failures with null/different keys do not；anchor mismatch produces `stop-complete`; no usable new shape produces `stop-complete`; termination after fixed selection but before adaptive first pass and hard-cap-with-incomplete-evidence both produce `stop-complete`; only normal complete-enabled usable S1 produces recommendation `advance` with `recommendation_only=true` and `s2_authorized=false`.

- [ ] **Step 3: Implement comparisons and classifications**

Apply §0.3–0.6 without introducing status aliases. Implement the common-failure whitelist and cross-case reducer once as pure functions consumed by every execution/analysis gate. `accepted` requires all applicable returned bound tracks or uniquely canonicalized individuals stable; no-bound-found without spectral completeness becomes `unsupported`; finite Im/eigen-residual/power-normalization/contract failure becomes `measurement-invalid`; missing exhausted evidence becomes `failed`; mesh unresolved becomes `grid-sensitive`; domain/order unresolved becomes `sensitivity-failed`. `rejected-physics` remains in the closed schema for a future independently preregistered physical gate, but current S1 classifier must not manufacture it from a numerical-quality failure.

- [ ] **Step 4: Implement deterministic adaptive selection**

Use the exact §0.5 score, select at most two, produce one frozen `adaptive-selection.json`, and never reselect after seeing an extra result.

- [ ] **Step 5: Run all gate/selection tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_analysis.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit gates and selection**

```bash
git add scripts/progressive_s1_analysis.py tests/maxwell_modes/test_progressive_s1_analysis.py
git commit -m "feat: classify S1 stability and adaptive checks"
```

### Task 8: Implement authorization, atomic execution, recovery, and retry

**Files:**
- Modify: `scripts/run_progressive_s1_cross_sections.py`
- Modify: `tests/maxwell_modes/test_progressive_s1_campaign.py`

**Interfaces:**
- Produces: CLI `authorize --stage anchor|main`, `terminate --message-file`, `run-next --phase anchor|main|adaptive`, `retry --planned-id`, `recover --attempt-id`, append-only claim/finish events
- Consumes: immutable manifest, preflight decision, explicit authorization, explicit phase-parent evidence, Task 5 validator and Task 6 anchor self-contract

- [ ] **Step 1: Write failing fake-producer execution tests**

Test exact authorization/termination schemas and limits, explicit accepted preflight authority binding, and every `PhaseParentRefs` combination. Require missing/blocked/alternate preflight, missing authorization, wrong source digest, wrong phase, main-before-anchor, missing or alternate-but-valid anchor analysis at main authorization/claim, adaptive-before-fixed-selection, alternate-but-valid fixed analysis/selection, completed fingerprint, hard cap, anchor retry, existing termination and existing terminal authority all fail before the fake `Popen` is called; verify claim bytes permanently bind the exact accepted parents, including the ordered case-analysis manifest list and exact previous-finish ledger tail. For main claims, require missing/extra/stale/duplicate case roots and duplicate common keys from two roots, one root plus one partial case, or two coarse/medium partial cases to refuse before `Popen`, while a single case-specific failure permits later independent cases. For adaptive claims, synthesize the same key in two selected independent cases and require the next run or retry to recompute from fixed-bound roots plus adaptive evidence and call `Popen` zero times. Test `terminate` needs an exact message file, locks against active runs, publishes once, supports zero-claim anchor stop with `ledger_tail=null`, binds the exact current finish for nonzero claims, rejects a path/hash/history-tampered tail, and permanently blocks authorize/new claims without pretending to be a final decision.

- [ ] **Step 2: Run the authorization/state tests and see the intended failure**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "authorization or termination or phase_gate" -v
```

Expected: FAIL because authorization and phase-gate interfaces are absent.

- [ ] **Step 3: Implement authorization, termination and phase gates from §0.10**

Use the §0.10 same-filesystem temp + fsync + no-replace hard-link publisher for authorization/termination records, reject the fixed terminal authority gate, and require explicit anchor-analysis/selection/case-analysis parents. Inject crashes before and after publication for both fixed record kinds: before publication leaves no campaign-visible target and permits a retry; after publication leaves one complete immutable target and a retry refuses it. Do not open a subprocess in this step.

- [ ] **Step 4: Write failing lock, claim, interruption, and recovery tests**

Use two processes against one synthetic campaign. Require exactly one nonblocking `flock` winner, an atomic claim before fake spawn, a spawn event immediately after successful `Popen`, claim count retained after injected parent failure, all new runs blocked by unfinished claim, `recover` refusing while the inherited lock is held, and recovery producing one immutable finish event after lock release. Race `authorize` against `terminate` and `finalize`, and race `preflight/analyse/finalize/verify` against `run-next/retry`; require one lock winner, no post-terminal authorization/termination, and an immutable ordered snapshot. Inject failures on both sides of spawn-event creation and verify confirmed/indeterminate counts remain honest. Tamper with the path, bytes or SHA-256 of claim/spawn `FileRef`s and require downstream event validation to fail closed；also replace a self-consistent older finish history and require the next claim's current-tail/ordinal check to reject it.

- [ ] **Step 5: Run the ledger tests and see the intended failure**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "claim or lock or recover" -v
```

Expected: FAIL because atomic ledger/recovery is absent.

- [ ] **Step 6: Implement the exact §0.11 ledger transaction**

Implement the one-lock command wrapper, atomic event writes with fixed event paths and hash-bound predecessor refs, inherited lock, conservative claim charging, signal forwarding and recovery without solver logic changes.

- [ ] **Step 7: Write failing fake-producer staging/publication tests**

Test that each `run-next` starts at most one process with exact command `bin/notes7-modes solve INPUT --output ATTEMPT_PRODUCER_ROOT`; stdout/stderr stay outside the producer fingerprint directory. A partial bundle stays quarantined. A complete bundle is validated before `os.replace`; event stores both obsolete stdout staging provenance and final published path. Exit 1 with a complete producer-rejected bundle is validated; exit 1 with absent/partial bundle (the stable `ModeSolveError`/`RuntimeError` boundary) is `failed` and retry-eligible only in main/adaptive; exit 2/127 without a complete bundle is `failed`; exit 0 with missing/malformed stdout or absent/partial/malformed bundle fails closed. The first coarse bundle must run the phase self-contract before publication; any coarse/medium/fine/d6 anchor artifact/measurement/failure terminal reason must prevent every subsequent anchor spawn.

- [ ] **Step 8: Run staging tests and see the intended failure**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "run_next or staging or publication or anchor_seed" -v
```

Expected: FAIL because safe producer execution/publication is absent.

- [ ] **Step 9: Implement one-process execution and publication**

Call only the frozen launcher, pass the hash-verified accepted-preflight `LineageExpected.producer_environment` into every Task 5 validation/recovery call, consume Task 5–6 evidence, then publish or quarantine exactly as §0.10–0.11 specify.

- [ ] **Step 10: Write failing deterministic retry tests**

Require only missing/incomplete main/adaptive attempts to be eligible, only the first eligible planned ID to be accepted, one retry per ID, two total, identical input/fingerprint, and complete `measurement-invalid` attempts to be ineligible. Require each retry claim's `RetryParentRefs` to bind the exact prior claim/finish; missing, alternate, path-tampered or hash-tampered refs fail before `Popen`. Require `run-next` to advance past a failed first attempt; only `retry` may repeat it. Main retry before all 26 first-pass terminal events and adaptive retry before every selected first-pass terminal event must fail before `Popen`; fixed analysis before the deterministic main retry sweep ends, fixed re-analysis after any adaptive claim, and normal complete before the adaptive retry sweep ends must fail; any main claim after the selection ledger tail or first adaptive claim must fail. Before each main retry, require the exact latest case-analysis roots; after a retry finish, require a fresh affected-case root before any later retry. Cover an adaptive failure after selection.

- [ ] **Step 11: Implement retry eligibility and order**

Use claim events, not directory presence, for counts and attempt numbers. Never delete or overwrite an attempt.

- [ ] **Step 12: Run all execution tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -v
```

Expected: PASS with fake producers only and zero real eigensolves.

- [ ] **Step 13: Commit the execution state machine**

```bash
git add scripts/run_progressive_s1_cross_sections.py tests/maxwell_modes/test_progressive_s1_campaign.py
git commit -m "feat: add bounded immutable S1 execution ledger"
```

### Task 9: Implement versioned analysis, reports, and final audit

**Files:**
- Modify: `scripts/run_progressive_s1_cross_sections.py`
- Modify: `tests/maxwell_modes/test_progressive_s1_campaign.py`

**Interfaces:**
- Produces: CLI `analyse`, `finalize`, `verify` and the permanent deliverables listed under 文件结构

- [ ] **Step 1: Write failing analysis-seed and explicit-parent tests**

Require exact §0.9 seeds/IDs and three-file SourceRef runtime inventories, FileRef/SourceRef type separation, immutable analysis roots, explicit preflight authority/root, frozen source inventory, and exact `termination_request: FileRef|null` absence/presence binding. Cover partial-anchor scope including rejection of one successful coarse as nonterminal, revalidation of the early-terminal predicate at complete scope, `scope=case` argument rules, post-retry case snapshots, repeatable case-analysis parents for fixed/partial-main complete, the exact main-non-anchor terminal-d6 parent set (never an extra rectangle root), termination after a main case's coarse or medium attempt with no illegal case root, complete-scope parent matrix, explicit parent hash validation and no glob/mtime selection. For fixed scope, prove the manifest excludes selection, selection points one-way to it, and the only extra files are the exact allowed pair；also make the second same-definition failure occur on the last mandatory main finish and on the last retry, and require fixed publication to refuse both times in favor of partial-main complete.

- [ ] **Step 2: Run the analysis-version tests and see the intended failure**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "analysis_seed or explicit_parent" -v
```

Expected: FAIL because versioned analysis is absent.

- [ ] **Step 3: Implement immutable analysis snapshots**

Snapshot the explicit manifest/preflight/authorization/ledger/bundle/background/selection sources before computing. Write a new analysis ID/root and manifest without mutating any source.

- [ ] **Step 4: Write failing authoritative JSON/CSV tests**

Use synthetic records for all seven closed statuses, with `rejected-physics` explicitly marked schema-only/future-independent-physical-gate and requested-eight no-bound mapped only to `unsupported`. Require exact table columns, evidence levels, all claims/attempts, every bound/cutoff/cluster track, both overlap grids, comparison pairs, canonical nullable metrics, exact complex/ArrayRef round-trip, full-precision gate records, realized-area eligibility, hypotheses, old 1C comparison, exact `CommonFailureEvidence` records/reducer result, retry/adaptive counts and remaining budget. Require `background-evidence.csv` to include triangle, uniform pair, S0 manifest/index/convergence, final literature comparison and their usage limits.

- [ ] **Step 5: Implement qualification JSON and CSV projections**

`qualification-evidence.json` is authoritative and unrounded; CSV cells are projections. Empty/not-yet-final case conclusions are JSON `null`, never a new status string.

- [ ] **Step 6: Run the table-contract tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "qualification or csv or background" -v
```

Expected: PASS.

- [ ] **Step 7: Write failing plots/atlas tests**

Require convergence/domain/order/adaptive plots, principal and degenerate-subspace field panels, axis labels/units, case/status captions and a Markdown field atlas whose image links resolve within the report root. Synthetic fixtures only.

- [ ] **Step 8: Implement plots and field atlas, then run their tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -k "plot or atlas" -v
```

Expected: PASS; no solver invocation.

- [ ] **Step 9: Write failing Chinese-report and decision tests**

Require every report statement below, the four hypothesis outcomes, seven case conclusions/reasons/evidence levels, and exact §0.6/§0.12 decision schema.

- [ ] **Step 10: Implement the Chinese physical report and decision**

`stage-report-zh.md` must answer in this order: 方程条件是什么；本次 8-mode 搜索窗返回的哪些 bound tracks/简并子空间可靠；`n_eff/A_eff/confinement/TE` 怎样变；经验 sensitivity envelope 多大且不是严格误差上界；哪些结果只是 polygonalized geometry；哪些失败是数值/测量无效、程序失败或真正独立物理门失败；requested-eight no-bound 必须写全谱 coverage 不足而不能称稳定负物理；S0 结论只读且文献比较来自 final-summary 的历史副本，当前树中原 literature matrix 不可用；`Psi not reconstructed`；raw FEM coefficient vectors unavailable。不得报告 reflection、transmission 或 loss，因为 S1 是均匀截面 eigenproblem。

- [ ] **Step 11: Write failing report-ID, inventory and verify tests**

Test exact report seed/complete-only parent, the exact payload→artifact inventory→campaign file manifest→report manifest→terminal authority DAG with no hash loop, every frozen input/event/bundle/analysis/report payload, all four terminal parent branches, termination evidence, missing/extra/stale case-analysis roots, tampering, symlink escape, budget, mutually exclusive statuses, fingerprint, lineage, finalize-vs-run shared-flock contention, post-terminal claim refusal and explicit `--report-root` selection. Explicitly create a normal complete analysis with `termination_request=null`, publish a valid termination request, then require finalize of that stale parent to fail and a new complete analysis binding the request to be required.

- [ ] **Step 12: Implement finalize and independent verify**

Implement the exact §0.12 acyclic inventories and atomic authoritative report directory, including each declared exclusion and the final one-way terminal authority. `finalize` accepts only a validated terminal `scope=complete` analysis, rechecks the frozen termination presence/hash as well as ledger tail, and is the sole writer of the final decision. `verify` recomputes rather than trusting stored totals, refuses an unfinished claim and uses the same campaign flock.

- [ ] **Step 13: Run the full report/audit tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_campaign.py -v
```

Expected: PASS with synthetic data only.

- [ ] **Step 14: Commit reporting and audit**

```bash
git add scripts/run_progressive_s1_cross_sections.py tests/maxwell_modes/test_progressive_s1_campaign.py
git commit -m "feat: report and audit S1 cross-section evidence"
```

### Task 10: Complete preparation verification and zero-simulation preflight

**Files:**
- Read: all files created in Tasks 2–9
- Write externally after approval of plan execution: permanent S1 directory, but no solver bundle

**Interfaces:**
- Produces: verified campaign code and atomic `preflight/authoritative/{preflight-report.json,preflight-authority.json}`
- Must leave: solver invocation count exactly 0

- [ ] **Step 1: Run only the no-eigensolve focused tests**

```bash
.environments/maxwell-2d/bin/python -m pytest tests/maxwell_modes/test_progressive_s1_contract.py tests/maxwell_modes/test_progressive_s1_analysis.py tests/maxwell_modes/test_progressive_s1_campaign.py tests/maxwell_modes/test_artifacts.py tests/maxwell_modes/test_cli.py tests/maxwell_modes/test_examples.py tests/maxwell_modes/test_geometry.py tests/maxwell_modes/test_launcher.py tests/maxwell_modes/test_schema.py tests/maxwell_modes/test_workflow.py::test_converge_records_each_level_and_effective_index_drift -v
```

Expected: PASS; the selected workflow convergence test is monkeypatched and does not run an eigensolve.

- [ ] **Step 2: Verify stable components are unchanged**

Run the Task 1 diff command again, recompute the source aggregate and lock hash, and require exact pinned values.

- [ ] **Step 3: Materialize the permanent campaign and run preflight**

Use the locked Python and explicit `PYTHONPATH`:

```bash
s1_campaign_root=$(PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py materialize --output-root /home/guoba/projects/summer-research/maxwell-results/progressive-s1-cross-sections --spec-path /home/guoba/projects/summer-research/.worktrees/maxwell-solver/docs/superpowers/specs/2026-08-22-maxwell-progressive-stability-research-design.md --plan-path /home/guoba/projects/summer-research/.worktrees/maxwell-solver/docs/superpowers/plans/2026-08-22-s1-cross-section-stability-implementation-plan.md)
s1_preflight_root=$(PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py preflight --campaign-root "$s1_campaign_root")
```

`materialize/preflight` stdout 必须分别只包含绝对 campaign/preflight root，诊断信息写 stderr。逐字节验证 `s1_preflight_root == "$s1_campaign_root/preflight/authoritative"`、authority 指向 report、preflight `status=accepted`、`solver_invocations=0`、all seven `check` records present、campaign manifest hash unchanged 且无 `bundles/` entries. If blocked, do not authorize; use该显式 preflight root走 Task 14 的 preflight-blocked complete/finalize 分支并向总指挥报告。A separately approved campaign-code correction creates a different content-addressed campaign ID and preserves the blocked campaign/report.

- [ ] **Step 4: Apply the fail-closed preparation branch**

If a repository test/hash check fails before a campaign/preflight is published, do not patch opportunistically or authorize a solve; preserve the command/output, report `preparation-blocked`, and end. If the atomic preflight is published with `status=blocked`, do not authorize; finalize that immutable campaign through Task 14's preflight-blocked branch before reporting. A later, separately approved correction task must start from a new commit, repeat every Task 10 step, and materialize a different campaign ID. Any required stable solver change remains out of scope and requires a new user decision.

### Task 11: Explicit checkpoint before any eigensolve

**Files:**
- Create externally only after real approval: `frozen-inputs/authorization-anchor.json`

**Interfaces:**
- Consumes: accepted zero-simulation preflight and a new user message explicitly authorizing at most 4 anchor invocations
- Produces: immutable authorization evidence; otherwise no action

- [ ] **Step 1: Report preflight evidence to the commander**

Report source/lock hashes, seven geometry checks, area/domain audit, exact 30+2+2 budget and zero solver count.

- [ ] **Step 2: Wait for explicit anchor authorization**

The current “OK 开始吧” message authorizes planning handoff, not an eigensolve. Do not create an authorization record or invoke `solve` until the user explicitly approves “S1 rectangle anchor，最多 4 次”。

After that approval, the execution window saves the exact UTF-8 user message to a temporary explicit file and runs:

```bash
s1_authorization_path=$(PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py authorize --campaign-root "$s1_campaign_root" --preflight-root "$s1_preflight_root" --stage anchor --message-file "$s1_authorization_message_file" --max-new-claims 4)
```

Expected: one immutable `authorization-anchor.json`; claim count remains zero.

- [ ] **Step 3: Move solver execution to a new execution window**

The new window reads this plan, the spec, campaign manifest and preflight report, then uses `superpowers:executing-plans`. The commander window receives results and makes stage decisions; it does not babysit long eigensolves.

### Task 12: Run and judge the four-invocation rectangle anchor

**Files:**
- Append externally: attempts, events, up to four final bundles, analysis and anchor decision

**Interfaces:**
- Produces: generic producer contract evidence and anchor pass/stop decision

- [ ] **Step 1: Run only `m1-coarse`**

In the execution window, bind the exact paths reported by preflight and authorization, then invoke once:

```bash
s1_authorization_path="$s1_campaign_root/frozen-inputs/authorization-anchor.json"
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py run-next --campaign-root "$s1_campaign_root" --phase anchor --authorization "$s1_authorization_path"
```

Immediately validate the seven-file artifact contract, exact environment, 8 modes, field units/shapes, power/eigen metrics, Poynting sign and artificial-phase self-contract. Any failure stops anchor without retry.

- [ ] **Step 2: Run medium, fine and d6 one at a time**

After each valid publication, invoke the same one-invocation command exactly once again, for three further calls total. Never start another if the ledger count or source identity is wrong.

- [ ] **Step 3: Analyse after four valid bundles or the first immutable anchor terminal reason**

Run and capture the explicit parent:

```bash
s1_anchor_analysis_root=$(PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py analyse --campaign-root "$s1_campaign_root" --preflight-root "$s1_preflight_root" --scope anchor)
```

On the success path, wait for all four valid bundles, track modes coarse→medium→fine and fine→d6, apply all mesh/domain gates, then compare `m1-fine` principal `n_eff` with the frozen old 1C value. On artifact/self-contract/measurement early stop, invoke the same command immediately with the available 1–4 attempts. If the user explicitly stops before completion, first freeze that exact message with the `terminate` CLI, then analyse the available 0–4 attempts. The partial snapshot must have `main_enabled=false`, explicit missing-evidence reasons and exact claims used. Verify the returned analysis manifest/hash and immutable anchor conclusion in either path.

- [ ] **Step 4: Enforce the anchor hard stop**

If any gate or `0.003` comparison fails, do not write a decision from the runner. Set the explicit `s1_terminal_parent_analysis_root="$s1_anchor_analysis_root"`, leave the remaining six shapes unrun, and execute Task 14's anchor-early complete/finalize/verify branch; only finalization writes `next-stage-decision=stop-complete` or `blocked` with its report ID. If accepted, return evidence to the commander before main execution.

### Task 13: Run the six new shapes under a second finite authorization

**Files:**
- Create externally only after real approval: `frozen-inputs/authorization-main.json`
- Append: remaining attempts/events/bundles

**Interfaces:**
- Consumes: accepted anchor and a new user authorization whose ceiling preserves the campaign hard cap 34
- Produces: fixed main matrix, at most two retries and at most two adaptive bundles

- [ ] **Step 1: Obtain and freeze main authorization**

Do not infer it from anchor authorization. Report remaining planned configurations and remaining hard budget first.

After the user explicitly authorizes up to 30 additional claims, save that verbatim message and run `authorize --campaign-root "$s1_campaign_root" --preflight-root "$s1_preflight_root" --stage main --message-file "$s1_main_authorization_message_file" --max-new-claims 30 --anchor-analysis-root "$s1_anchor_analysis_root"`; verify the returned record starts at claim count 4, binds the same preflight plus exact anchor manifest/decision and has campaign ceiling 34.

- [ ] **Step 2: Run fixed main configurations one invocation at a time**

Set `s1_authorization_path="$s1_campaign_root/frozen-inputs/authorization-main.json"` and initialize `s1_current_case_analysis_args=()`。Before every main invocation, rebuild that Bash array solely from the explicit latest fresh case-analysis roots, sorted by case ID, as repeated pairs `--case-analysis-root ROOT`; it is empty until the first non-anchor d6 terminal finish. Invoke once per configuration:

```bash
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py run-next --campaign-root "$s1_campaign_root" --phase main --authorization "$s1_authorization_path" --anchor-analysis-root "$s1_anchor_analysis_root" "${s1_current_case_analysis_args[@]}"
```

Follow the exact case order in §0.2. After each case's d6 planned attempt reaches a terminal finish event—even if its bundle is absent—run `analyse --campaign-root "$s1_campaign_root" --preflight-root "$s1_preflight_root" --scope case --case-id CASE_ID --parent-analysis-root "$s1_anchor_analysis_root"` and store this provisional explicit root by case ID. If that d6-terminal case later gains any case-relevant finish event (including slot/ridge o2 or a retry), regenerate its case analysis immediately and replace only the in-memory/path-map entry before the next claim; then rebuild the ordered argument array. Continue independent cases after one case-specific failure, but once the frozen reducer finds the same non-null §0.6 `common_failure_key` in two independent cases—including partial-case finish evidence—the next runner precheck must stop with zero `Popen`. Old roots remain immutable evidence but never enter a later claim/fixed analysis after their case tail changed.

- [ ] **Step 3: Apply the deterministic main retry sweep**

After all mandatory main first attempts have terminal finish events, repeatedly query the explicit ledger and retry only the first eligible incomplete main planned ID using `retry --campaign-root "$s1_campaign_root" --planned-id "$s1_retry_planned_id" --authorization "$s1_authorization_path" --anchor-analysis-root "$s1_anchor_analysis_root" "${s1_current_case_analysis_args[@]}"`, until no eligible main failure remains or the two-retry cap is used. After each retry finish, regenerate that affected case's analysis (when its d6 is terminal), replace its map entry and rebuild the ordered args before querying or attempting the next retry. No changed input and no deletion of the failed attempt. Then rerun `analyse --scope case` with the explicit preflight/anchor parents for every main case, including cases with exhausted missing d6 evidence, and build `s1_final_case_analysis_roots` solely from these post-retry snapshots; these replace, never mutate, provisional roots.

- [ ] **Step 4: Run slot and ridge order checks**

Compare each to its own `m1-fine` bundle using the same multi-metric thresholds. A failed order comparison is `sensitivity-failed`; no order-3 or changed mesh is allowed.

- [ ] **Step 5: Freeze the fixed analysis and run at most two adaptive checks**

After the fixed matrix and main retry sweep terminate, run `analyse --campaign-root "$s1_campaign_root" --preflight-root "$s1_preflight_root" --scope fixed --parent-analysis-root "$s1_anchor_analysis_root"` plus one repeatable `--case-analysis-root ROOT` for every exact root in `s1_final_case_analysis_roots`. This command rechecks the common-blocker predicate even when its second hit was the last finish; if it refuses for that reason, skip adaptive and use Task 14's partial-main branch. Otherwise bind `s1_fixed_analysis_root` plus its exact `adaptive-selection.json`. Execute each selected spec one at a time with the complete command below; the selection's source manifest binds the fixed parent, and no outcome may trigger reselection.

```bash
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py run-next --campaign-root "$s1_campaign_root" --phase adaptive --authorization "$s1_authorization_path" --anchor-analysis-root "$s1_anchor_analysis_root" --selection-path "$s1_selection_path"
```

- [ ] **Step 6: Apply the deterministic adaptive retry sweep**

After all selected adaptive first attempts terminate, first let the runner recompute the common-blocker predicate from the fixed-bound roots plus current adaptive evidence. If two independent cases share one non-null §0.6 `common_failure_key`, do not spend a retry. Otherwise use any remaining portion of the same two-retry campaign cap on the first eligible incomplete adaptive planned ID with the complete command below. Repeat the same blocker precheck before every retry; stop when none remain or claim count reaches 34.

```bash
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py retry --campaign-root "$s1_campaign_root" --planned-id "$s1_retry_planned_id" --authorization "$s1_authorization_path" --anchor-analysis-root "$s1_anchor_analysis_root" --selection-path "$s1_selection_path"
```

- [ ] **Step 7: Stop at the first terminal condition**

Stop on common blocker, explicit user stop, or invocation count 34. For an explicit user stop, save that exact UTF-8 message and first run `terminate --campaign-root "$s1_campaign_root" --preflight-root "$s1_preflight_root" --message-file "$s1_termination_message_file"`; without the resulting immutable request, partial completion is not eligible. If terminal state occurs before fixed analysis, set `s1_terminal_parent_analysis_root="$s1_anchor_analysis_root"`，then regenerate `analyse --scope case` for every d6-terminal case whose case-relevant ledger tail changed since its stored root; after a newly published termination request, regenerate every d6-terminal case so each seed binds that exact request. Pass only this exact fresh ordered root set to complete analysis. A case stopped at coarse/medium/fine has no case root and is represented directly by frozen ledger/bundle evidence. This refresh is mandatory for stops after slot/ridge o2 and after any retry. If fixed analysis already exists, set the terminal parent to `s1_fixed_analysis_root`. Unused retry/adaptive capacity is not converted into new geometries or parameters, and the runner does not write the final decision.

### Task 14: Finalize and independently verify S1

**Files:**
- Produce externally: all final CSV/JSON/plots/report/manifests from 文件结构

**Interfaces:**
- Produces: immutable S1 evidence package and evidence-based next-stage recommendation

- [ ] **Step 1: Choose exactly one explicit complete-analysis branch**

Use the same `s1_preflight_root` captured in Task 10 and never discover a parent from the filesystem:

- preflight blocked: `analyse --campaign-root "$s1_campaign_root" --preflight-root "$s1_preflight_root" --scope complete`，不带 analysis parent；
- anchor early stop: add `--parent-analysis-root "$s1_anchor_analysis_root"`；
- partial main before fixed: require a ledger-derived common blocker/hard cap or valid termination request, add `--parent-analysis-root "$s1_anchor_analysis_root"`, and repeat `--case-analysis-root ROOT` only for the exact fresh post-terminal root of each case whose d6 attempt is terminal；these must be the refreshed roots from Task 13 Step 7, not merely the first provisional snapshots；earlier partial case evidence comes directly from the frozen ledger/bundles；
- normal fixed/adaptive completion or terminal after fixed: add `--parent-analysis-root "$s1_fixed_analysis_root"`。

Capture the one returned absolute path as `s1_complete_analysis_root`. The command must reject a nonterminal ledger, the wrong branch, missing/extra/stale case parents, a non-complete analysis scope or any source mutation；its seed must explicitly bind the current termination request `FileRef` or `null`.

- [ ] **Step 2: Finalize and verify that explicit complete snapshot**

Run:

```bash
s1_report_root=$(PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py finalize --campaign-root "$s1_campaign_root" --analysis-root "$s1_complete_analysis_root")
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-2d/bin/python scripts/run_progressive_s1_cross_sections.py verify --campaign-root "$s1_campaign_root" --report-root "$s1_report_root"
```

Expected: all final hashes match, every invocation and bundle is indexed, count `<=34`, retry count `<=2`, adaptive count `<=2`, statuses are mutually exclusive, and only this step creates a `next-stage-decision` containing the actual report ID.

- [ ] **Step 3: Check scientific wording**

Confirm the report distinguishes stable returned bound tracks, requested-eight no-bound with insufficient spectral coverage, numerical/measurement invalidity, independently gated negative physics if any, and program failure; identifies polygonalized circles/ellipses; labels slot/hybrid disconnected; does not claim total bound-mode multiplicity, loss/transmission/reflection; writes `Psi not reconstructed`.

- [ ] **Step 4: Run an independent read-only audit**

Use a fresh reviewer to recompute source/lock/spec hashes, bundle manifests, case fingerprints, budget arithmetic, mode assignment evidence and every threshold decision without editing outputs.
If this post-final audit finds an error, mark the handoff as requiring a separately approved zero-solver correction campaign; do not write a second report into this terminal campaign.

- [ ] **Step 5: Hand results back to the commander**

Report conditions supplied to Maxwell's eigenproblem, which modes are stable, numerical uncertainties, exact failures, total invocation count and whether `next-stage-decision` recommends `advance`、`stop-complete` or `blocked`. This recommendation does not authorize S2.

---

## 执行交接

准备/代码任务（Tasks 1–10）不含 eigensolve，可在计划批准后执行。真实求解必须在 Task 11 再次停下，取得 rectangle anchor 最多 4 次的明确授权，并转入新的执行窗口；anchor 通过后，六种新截面还需要第二个有限授权。
