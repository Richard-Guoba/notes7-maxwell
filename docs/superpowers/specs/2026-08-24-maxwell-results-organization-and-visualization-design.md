# Maxwell 结果整理与阶段可视化设计

**日期：** 2026-08-24

**状态：** 对话设计已批准，等待书面规格复核

**范围：** 整理 `/home/guoba/projects/summer-research/maxwell-results` 的阅读入口，并为 S1 后处理/后续授权及未来 S2–S9 阶段冻结必要图表合同

**不授权：** 本文件不授权 Maxwell 求解、不授权重跑、不授权移动或删除原始结果、不授权修改 solver

## 1. 目标

研究者应当能够从一个入口按“阶段 → 几何族 → 具体参数案例 → 数值验证”查看：

1. 求解的方程、物理条件和边界条件；
2. 几何及其全部实际参数；
3. `几何 × 参数 × 验证 = solver invocations`；
4. 数值稳定性和失败状态；
5. 求得的电磁场及其准确语义；
6. transmission、reflection、insertion loss、purity、phase、split ratio、imbalance 和功率闭合等适用器件性能；
7. 原始 bundle、输入、结果、场数组、图片和 manifest 的可追溯链接。

主要信息用表格、场图、几何图和参数图表达。文字只解释方程条件、图表语义、结论边界及异常原因，不能代替结构化数据。

## 2. 已有证据状态

### 2.1 S0

S0 六个权威 campaign 共有 166 个有限器件 2D bundle：

| Campaign | 几何/参数情况 | 验证 | Solver invocations |
|---|---:|---:|---:|
| `master-minimum-2d` | 43 | 1 | 43 |
| `master-convergence-2d` | 7 | 3 | 21 |
| `master-dc-refinement-2d` | 18 | 3 | 54 |
| `master-mmi-refinement-2d` | 7 | 3 | 21 |
| `master-y-refinement-2d` | 7 | 3 | 21 |
| `master-sine-sensitivity-2d` | 1 | 6 | 6 |
| **合计** | 见各阶段定义 | — | **166** |

每个 bundle 均已有：

- `permittivity.png`：介电常数分布，同时表达离散后的器件几何；
- `field_ez_magnitude.png`：frequency-domain driven Meep `|Ez|` 场；
- `fields.npz`：原始复数场数组；
- exact input、`result.json`、日志和 manifest。

因此 S0 整理不得触发新求解。现有 166 张场图、166 张介电常数图及性能图只需索引、排版和核对。

### 2.2 S1

当前 S1 rectangle anchor 有三个 accepted bundle：coarse、medium、fine。每个 bundle 有八个模式的 `Ex/Ey/Ez/Hx/Hy/Hz` 复数数组，但没有渲染后的场图。`d6-fine` attempt 被信号中断，无完整 bundle 和场数据；anchor analysis 尚未形成。

S1 可在零新增 eigensolve 的前提下从已有 `fields.npz` 生成展示图。不得为缺失的 `d6-fine` 制造图片，也不得把前三个 bundle 写成完整 anchor 收敛结论。

## 3. 不可破坏的边界

1. `maxwell-results` 现有目录、bundle 和 manifest 原地保留。
2. 不重命名六个 S0 master campaign、`final-2d-summary`、S1 campaign 或历史 `wp08*`/`wp09*` 目录。
3. 不编辑任何已发布 bundle 内的文件。
4. 新内容是可重建的 presentation/index layer，不取代原始证据。
5. 新索引优先使用相对 `maxwell-results` 根目录的路径，同时保留原始绝对来源供审计。
6. 任何缺失指标写 `not available` 或 `not applicable`，不得写成数值零。
7. 画图不计为 Maxwell solver invocation，也不能成为自动重跑理由。

## 4. 推荐目录

```text
maxwell-results/
├── README.md
├── 00-research-dashboard/
│   ├── README-zh.md
│   ├── stage-summary.csv
│   ├── physical-cases.csv
│   ├── all-validations.csv
│   ├── dashboard-manifest.json
│   ├── S0-completed-2d/
│   │   ├── README-zh.md
│   │   ├── stage-summary.csv
│   │   ├── geometries/
│   │   │   ├── straight/
│   │   │   ├── circular-bend/
│   │   │   ├── euler-bend/
│   │   │   ├── sine-s-bend/
│   │   │   ├── quintic-s-bend/
│   │   │   ├── spline-s-bend/
│   │   │   ├── directional-coupler/
│   │   │   ├── mmi/
│   │   │   └── y-junction/
│   │   └── parameter-maps.md
│   ├── S1-cross-sections/
│   │   ├── README-zh.md
│   │   ├── stage-summary.csv
│   │   └── geometries/
│   │       └── rectangle-anchor/
│   └── historical-evidence/
│       └── README-zh.md
├── final-2d-summary/                 # unchanged
├── master-*/                         # unchanged
├── progressive-s1-cross-sections/    # unchanged
└── wp08*/wp09*/                      # unchanged
```

本设计不预建没有结果的 S2–S9 空目录。相应阶段真正产生证据时，由其实施计划在 dashboard 中追加阶段目录。

## 5. 数据层次和唯一键

### 5.1 几何族

几何族页面回答同一类结构在不同参数下的规律。它包含：

- 固定物理条件表；
- 参数轴及所有案例表；
- 每个案例的最高证据等级和状态；
- 性能参数图；
- 指向具体案例页的链接。

### 5.2 具体参数案例

具体案例表示一个不随数值验证改变的物理问题。`physical_case_key` 不得包含 campaign 名或 bundle fingerprint，否则同一个 sine 案例在 minimum、convergence 和 sensitivity campaign 中会被错误拆成三个案例。

`physical_case_key` 由下列 canonical physics identity 计算：

- dimensional model、材料、波长和偏振；
- topology、geometry family 和全部物理几何参数；
- 目标模式和物理端口定义；
- 明确属于研究轴的其他物理条件。

它排除 resolution、mesh/domain/order、PML、padding、monitor reference-plane position、停止条件、完全相同重试和 geometry-representation sampling level。这些属于数值验证或表示验证。`case_id` 作为人类可读别名保留，但不单独承担跨 campaign 合并。

案例页包含：

1. 几何与材料参数表；
2. 几何/介电常数图片；
3. 全部正式数值验证表；
4. 各验证场图；
5. 性能和稳定性表；
6. attempt、bundle、设计资格和阶段结论四层状态及原因；
7. 原始证据链接。

### 5.3 数值验证

同一物理案例的 R10/R14/R18、mesh/domain/order、PML/padding/monitor/decay 或其他预注册数值变化分别占 `all-validations.csv` 一行。它们不是新的物理参数案例。

每个 invocation/attempt 的唯一键为：

`physical_case_key + campaign_id + validation_id + attempt_ordinal`。

完整 bundle 另保存 bundle fingerprint；中断或失败 attempt 即使没有 fingerprint 也必须有唯一 invocation key。`physical-cases.csv` 一行一个物理案例，`all-validations.csv` 一行一个 invocation/attempt，两者通过 `physical_case_key` 连接。

每行至少保存：

- validation ID 和 changed factor；
- resolution/mesh/domain/order；
- exact input path；
- result、fields、field image、geometry image 和 manifest path；
- status、runtime 和 failure reason；
- 适用的数值质量和性能指标。

### 5.4 状态层次

Dashboard 不得用一个 `status` 列混合不同层次：

| 层次 | 回答的问题 | 例子 |
|---|---|---|
| Attempt/run | 进程是否完成并发布 bundle | completed、interrupted、failed |
| Bundle numerical/measurement status | 这一次求解和测量证据是否有效 | accepted、measurement-invalid、grid-sensitive 等所属 campaign 值 |
| Physical-case/design qualification | 同一物理案例的全部必要验证是否足以支持器件或模式声明 | qualified、not-qualified、pending、not-applicable |
| Stage decision/conclusion | 整个阶段是否完整及是否建议进入下一阶段 | complete、pending、advance、stop-complete、blocked，按原 stage schema 展示 |

S1 当前三个 bundle 可以是 accepted，同时 rectangle anchor 的 physical-case qualification 和 stage conclusion 仍为 pending。S0 的 DC/MMI/Y 单次计算可以 accepted，但对应设计仍然 not-qualified。Dashboard 必须同时显示这两个事实，不能用 bundle accepted 推导设计 qualified。

## 6. 标准页面布局

### 6.1 参数表

参数表分为三块，不能混在一个自由文本字段中：

| 分组 | 内容 |
|---|---|
| 公共物理 | dimensional model、波长、材料、偏振、目标模式 |
| 几何 | 长度、offset、radius、gap、width、separation 等实际适用参数 |
| 数值 | resolution/mesh、domain、PML、padding、monitor、停止条件、请求模式数 |

### 6.2 图片板

图片合同分两层，二者不能互相替代：

1. **逐 bundle 层：** 每个完整 bundle 必须可以展示其 realized geometry/permittivity 和本阶段声明的场视图；原始 bundle 已有图片时直接链接，只有 raw complex fields 时按冻结绘图语义生成，二者都缺失时明确写 unavailable；
2. **阶段总结层：** 另外生成 low/center/high、中心/带宽边缘或 nominal/positive/negative 等代表 montage，帮助比较趋势。

代表 montage 不能代替逐物理参数案例、逐正式 validation 的场图。每个完整 bundle 的 raw complex arrays 是场解证据，PNG 只是方便阅读的派生视图。

有限器件案例的第一图片板并排显示：

1. `permittivity.png`；
2. 对应的 driven `|Ez|` 场图。

三网格案例再显示 R10/R14/R18 场图对比。OFAT/sensitivity 案例显示 baseline 与全部变体的组合图。图片 caption 必须写场类型、分量、幅值处理、单位、分辨率及原始来源。

截面 eigenproblem 页面并排显示 realized geometry/mesh 与模式场。权威 analysis 已确认身份时，至少显示 principal bound mode 的 `|E|^2` 及 `|Ex|,|Ey|,|Ez|`；存在第二个可靠 bound mode 时再显示其 `|E|^2`。analysis 尚未形成时只按 producer raw mode index 展示并标 `identity pending`，不能预先称 principal。不得用图片数量暗示完整物理模式数。

同一 comparison panel 的绘图合同必须冻结：

- 相同物理窗口、坐标方向、aspect ratio 和长度单位；
- 明确的场归一化，有限器件优先按同一 incident power，eigenmode 按声明的 power normalization；
- 共用 color limits，或在每个 panel 醒目标注 `independent color scale` 并禁止从颜色强弱推断幅值收敛；
- magnitude 使用非负色标，phase 使用统一 cyclic `[-pi,pi]` 色标；
- caption 声明显示的是 raw、real part、magnitude、intensity 还是 normalized derivative。

S0 现有 `|Ez|` 图片使用 arbitrary units。它们可以原样链接；需要跨网格或跨参数比较幅值时，应从现有 `fields.npz` 用上述共同合同重新渲染，仍然不触发求解。任何 PNG 都只是 raw complex arrays 的派生视图，不能代替完整复场。

### 6.3 计算与稳定性表

有限器件至少显示：

| Validation | Attempt | Bundle status | Residual | Overshoot | Decay | Modal coverage | Runtime |
|---|---|---|---:|---:|---:|---:|---:|

截面 eigenproblem 至少显示：

| Validation | Attempt | Bundle status | Mode identity | Bound | `n_eff` | Eigen residual | Power error | Field overlap | Runtime |
|---|---|---|---|---|---:|---:|---:|---:|---:|

在 S1 权威 analysis 形成前，`Mode identity` 只能写 producer raw mode index，`Field overlap` 写 pending/not available。Dashboard 不自行追踪模式、不新算 overlap，也不据图片决定 principal track。权威 analysis 发布后才投影其 mode-track、phase-fixed overlap 和结论。

### 6.4 性能表

有限器件通用列为：

| Validation | T | R | Power residual | IL (dB) | Corrected purity | Phase | Bundle status |
|---|---:|---:|---:|---:|---:|---:|---|

Splitter 追加：各输出功率、split fraction、imbalance、relative phase 和 excess loss。

截面 eigenproblem 不展示器件性能空壳表，而展示 `n_eff`、propagation constant、effective area、confinement、TE fraction、normalization 和 mode identity。Transmission、reflection、insertion loss、S matrix 和器件 phase 明确为 `not applicable`。

## 7. 指标语义

### 7.1 场

- S0 有限器件图是 classical driven 2D scalar `Ez` scattering field。
- S1 截面图是 full-vector eigenmode fields。
- 两者不得互称，也不得称为 Notes7 `Psi`。
- 未重建时始终写 `Psi not reconstructed`。

### 7.2 Loss

- `insertion_loss_db` 与功率 transmission 的定义绑定。
- 材料模型为 lossless 时，material absorption 为零，但不代表器件 insertion loss 为零。
- `unmonitored_power`/power residual 只能标为未闭合功率，除非监测定义独立证明其为 radiation；不得自动改名为 radiation loss。
- S1 的 `Im(n_eff)=0` 或 normalized power `≈1` 不能解释为有限器件 propagation loss 为零。

### 7.3 幺正性和功率闭合

展示必须分开：

1. **Single-input power closure：** transmission、reflection、返回/输出功率、unmonitored residual 和 overshoot；
2. **Declared-port S-submatrix diagnostics：** 只有所有独立的声明端口通道输入列、统一端口相位规范和 power-wave normalization 都具备时，才计算该有限子矩阵的 singular values、contractivity 或 `S^dagger S-I` diagnostic；
3. **Full scattering-operator unitarity：** 还要求 lossless physics、完整传播/辐射通道集合及闭合的功率 accounting。缺少 radiation continuum、higher bands 或其他开放通道时不得声称完整幺正性。

现有 S0 多数结果只包含 intended input response，因此不能把小 residual 称为完整 S 矩阵幺正性。S3 若形成预注册的 screening matrix，需同时标明它只覆盖 physical-port band-1 channels；即使所有 physical ports 都有输入列，它仍只是 declared-port submatrix。未覆盖 band 1–4、辐射及其他开放通道时不能推广为完整 Maxwell scattering operator 的幺正性，submatrix 缺功率也不自动表示材料吸收。

## 8. 后续 S 阶段必要图合同

本节是未来 S2–S9 实施计划的强制输入。每份未来实施计划必须逐项列出适用图片、数据来源、生成时点、验证命令和永久路径。

已经冻结并开始执行的 S1 campaign 不修改原 specification、plan、manifest 或哈希。若 S1 获得后续授权继续 anchor/main，执行提示词或独立零 solver companion plan 必须引用本节，在原 campaign 外生成对应展示层；当前三个 bundle 和任何未来 S1 terminal bundle 都纳入同一逐 bundle 图片合同。该 companion 只展示原 S1 权威 analysis 产生的 mode tracks、overlap 和结论，不自行替代 analysis。

| 阶段 | 必要表格 | 必要图片 |
|---|---|---|
| S0 已有 2D | 逐案例参数、逐验证性能和状态 | 每个 bundle 的 permittivity 与 driven `abs(Ez)`；收敛、参数图和 sensitivity 图 |
| S1 截面 | 逐模式 `n_eff`、Aeff、confinement、TE fraction、residual、normalization、overlap | realized geometry/mesh；principal `abs(E)^2` 与 `abs(Ex),abs(Ey),abs(Ez)`；可靠第二 bound mode；mesh/domain convergence |
| S2 新单波导 | 三网格性能、OFAT、geometry representation 和 equivalence | 每个几何的 permittivity、三网格 `abs(Ez)`；baseline/OFAT 场对比；metric convergence |
| S3 双波导 | mode block、端口功率、各输入列、split/phase、screening S diagnostics | 截面 mode fields；每个 active input 的器件场；端口布局图；S magnitude/phase heatmap；输出功率图 |
| S4 单参数规律 | 参数值、数值不确定度、相邻变化与规律门 | 每个参数点/validation 的声明场图；另做 metric-versus-parameter 曲线及误差条、low/center/high montage 和必要的 dimensionless 横轴图 |
| S5 正式资格 | 所有资格门、OFAT、补充输入列和最终状态 | gate-utilization 图；OFAT 变化图；候选场图对比；适用的 S/passivity/reciprocity 图 |
| S6 波长响应 | 每波长两网格 T/R/IL/purity/phase 和模式身份 | 每个波长/validation 的声明场图；另做光谱曲线及数值差异带、band/identity 图和中心/带宽边缘 montage |
| S7 几何容差 | nominal、正负扰动、两网格不确定度和变化量 | tolerance response 图；nominal/negative/positive 几何与场 montage；性能变化误差条 |
| S8 条件式 3D | measurement accounting、3D metrics、2D/3D 对照 | 3D geometry/mesh；输入功率 accounting 示意；场切片/矢量或 isosurface；2D/3D 对照。若 blocked 则不伪造图 |
| S9 综合 | 全阶段 geometry × parameter × validation、证据等级和最终结论 | 截面/路径/双波导总图谱；统一场图集；参数、波长、容差总图；限制和不可用项图例 |

### 8.1 计划中的固定绘图任务

未来每个 S 阶段实施计划必须在 analysis 完成后、terminal finalize 前设置一个独立的零 solver 绘图任务：

1. 从 hash-verified bundles 读取数据；
2. 生成预注册的表格和图片；
3. 为每张图片写 source refs、语义、单位和 SHA-256；
4. 检查图片 inventory 与 terminal cases 对应；
5. 生成 field atlas 和 performance atlas；
6. 只有绘图/索引验证通过后才完成阶段展示层。

绘图失败只阻止 presentation layer 完成，不得改变已经确定的物理 bundle 状态，不得自动消耗 solver retry。修复绘图不得覆盖原始 bundle。

## 9. 生成流程

```text
immutable campaign bundles
  -> verify manifest and source refs
  -> normalize geometry/case/validation rows
  -> extract applicable metrics without filling missing values
  -> link existing images or render declared views from raw fields
  -> build geometry-family tables and case pages
  -> build stage atlas and parameter maps
  -> verify counts, links, captions and hashes
  -> publish replaceable dashboard version
```

Dashboard 可以重新生成，但每次发布应有自己的 manifest 和生成时间。原始 bundle 是权威数据，dashboard 是权威数据的可读投影。

## 10. 完整性和准确性检查

### 10.1 S0

- `all-validations.csv` 筛选 S0 后必须恰有 166 条 completed-bundle 记录；`physical-cases.csv` 是跨 campaign 去重后的物理案例数，不要求等于 166；S1 的三个 bundle 和一个 interrupted attempt 另计；
- 166/166 必须存在 field image、permittivity image、raw field 和 manifest；
- 指标值必须与 `results-index.csv`、`convergence-summary.csv` 或原始 `result.json` 一致；
- accepted/rejected/failed 不得由 dashboard 重新判定；
- 代表性 atlas 与逐案例 atlas 必须明确区分。

### 10.2 S1

- 只索引三个 accepted bundles 和一个 interrupted attempt；
- 三个 bundle 的八模式字段 inventory、shape、finite values 和单位必须验证；
- 生成的场图必须可追溯到 bundle fingerprint 和 mode index/track；
- 没有权威 analysis 时只展示 raw mode index，mode track、overlap 和 principal identity 保持 pending；
- `d6-fine` 显示 interrupted 且 field unavailable；
- anchor conclusion 保持 pending，直至原 S1 流程产生有效 analysis/terminal evidence。

### 10.3 所有阶段

- 没有断链；
- 没有重复唯一键；
- 表格中的图片路径实际存在；
- 图片 caption 声明正确物理对象；
- 性能和数值稳定性不混用；
- `not available`、`not applicable` 和数值零严格区分；
- dashboard 生成期间 solver invocation count 为零。

## 11. 异常处理

- 原始文件缺失：显示缺失并记录 source path；不从截图反推数值。
- 指标定义不一致：按 campaign 分栏并标注定义；不强行合并。
- 图片缺失但 raw field 完整：只按预注册绘图语义后处理，不求解。
- raw field 也缺失：显示 unavailable，不重跑。
- manifest/hash 失败：不消费该数据，标为 evidence verification failed，并保留原状态供审计。
- 同一案例多个历史版本：权威版本与历史版本分层显示，不静默覆盖。

## 12. 实施边界和下一步

首个实施计划只允许：

1. 建立 `00-research-dashboard`；
2. 索引 S0 六批和当前 S1；
3. 复用 S0 现有图片；
4. 从 S1 三个 accepted `fields.npz` 生成必要模式图；
5. 验证所有表格、图片、链接和来源；
6. 保持 solver invocation count 为零。

它不处理环境、不删除历史 WP、不移动原始结果、不完成 S1 缺失的 `d6-fine`，也不执行任何未来 S2–S9 物理阶段。后续 S2–S9 的实施计划必须引用本设计第 8 节，并在各自固定 solver 预算之外加入零 solver 的绘图与展示任务。
