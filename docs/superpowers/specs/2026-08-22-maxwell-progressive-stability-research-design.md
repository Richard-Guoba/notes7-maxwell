# Maxwell 逐步扩大化稳定性优先研究设计

**日期：** 2026-08-22

**状态：** 已完成对话设计，等待书面规格复核

**范围：** Maxwell 波导几何研究的后续 S0–S9 路线；本文件本身不授权模拟

**首要原则：** 先证明解和测量稳定，再扩大物理覆盖

## 1. 要回答的物理问题

本研究不是从零开始，也不是开发新的 Maxwell 求解器。它要在已经验证过的数值基础上回答：

1. 波导截面形状如何改变允许模式、有效折射率、场分布、偏振成分、有效面积和约束因子？
2. 单波导路径和宽度变化如何改变 driven Maxwell field、透射、反射、未监测功率、模式纯度、插入损耗和相位？
3. 两条波导的失谐、耦合、间隙变化和几何不对称如何改变超模、功率转移、分光比例和完整散射矩阵？
4. 在解已经稳定的前提下，能否得到有限范围内可复现的参数规律、波长规律和几何容差规律？
5. 哪些结论在 2D 理想模型内可靠，哪些必须等待修正后的 3D 测量设计？

研究策略是“少量但种类广的代表案例 → 数值毕业门 → 一维参数规律 → 候选资格审查 → 波长与容差 → 条件式 3D”。稳定但性能不佳的结果是可信负物理结果，不是求解失败。

## 2. 本文件与既有计划的关系

已有 166 次 2D 研究及其最终总结保持不变。本文件不覆盖、不重解释、不重跑这些结果。

- 已完成结果的实证权威：`/home/guoba/projects/summer-research/maxwell-results/final-2d-summary/generation-manifest.json`、`results-index.csv` 和 `convergence-summary.csv`
- 历史固定矩阵计划及参数出处：`docs/research-master-plan.md`
- 历史预注册机器矩阵：`docs/research-case-matrix.json`
- 稳定 2D 求解源码：`ae5606ad4bdc2be508ae649107e0a501627cafa8`
- 有限器件环境：`/home/guoba/projects/summer-research/.environments/maxwell-device`，锁文件 `environments/maxwell-device-explicit.lock.txt`
- 已有 FEM 模式环境：`/home/guoba/projects/summer-research/.environments/maxwell-2d`，锁文件 `environments/requirements-linux-2d.lock`

`docs/research-master-plan.md` 和 `docs/research-case-matrix.json` 仍是历史计划与参数出处，但它们本身没有归档 166 次结果。六个 campaign 的实际状态以 `final-2d-summary` 的 generation manifest 和索引为准。编写本规格时冻结的 SHA-256 为：

- `generation-manifest.json`: `26feee524c71a642934240b8ff6971f79cc9c11c66e230d4222d2af7710d7b1d`；
- `results-index.csv`: `fcb25b5c9583934f3b4864ba1f28220fcfd4c083151e6467f5f27bf442f06253`；
- `convergence-summary.csv`: `eccf71dc4fedf0dd32e82205ed86492f0ec593e57101fc6f04197708ab897974`。

旧报告中的“2D study complete/完成并停止”是指原固定矩阵路线已经关闭，禁止在原范围内自动补点或重启失败搜索。它不禁止用户另行书面授权一个问题、案例和预算都不同的渐进式研究。本文件一旦通过书面复核，只取代旧计划尚未执行的未来扩展部分，不追溯改变旧结果。

当前规划工作树检出的是 `635dc24`，并含有用户的未提交修改。它不是未来模拟来源。任何执行窗口必须从稳定提交建立或确认只读的固定源码身份，并把提交哈希写入 campaign manifest。不得把当前工作树中的代码状态默认为稳定求解器。

## 3. 已完成基础：S0

S0 不产生新模拟，包含六个归档 campaign 的 166 个 solver invocations/index rows：

- 解析圆形/LP01 与 slab 基线；
- 全矢量 FEMWELL slab、`0.66 × 0.30 um` 矩形、三角形截面模式；
- 均匀双波导 even/odd supermodes、`Delta beta` 和 coupling 基线；
- 43 次 minimum 2D；
- 21 次代表案例收敛；
- 54 次 directional-coupler refinement；
- 21 次 MMI refinement；
- 21 次 symmetric-Y refinement；
- 6 次 `b-sine-l12-o1` 独立 sensitivity；
- 总计 166 个已有有限器件 2D bundle；仅就这六个 campaign 而言，`failed=0`；
- 其中 `7+18+7+7=39` 个设计具有三网格记录。

当前可靠结论是：

- `b-sine-l12-o1` 是带初筛、三网格收敛和独立 sensitivity 证据的最终可靠 2D 弯曲候选；
- 它的 sensitivity baseline result SHA-256 保持为 `0442a8d12e58481c699893bf12424df2bd339e62d84cde14e513aaf609460320`；
- `b-qsb-l12-o1` 也通过收敛，R18 插入损耗略低，但没有同等级独立 sensitivity 证据；
- 在已测固定范围内没有 qualified DC、MMI 或 symmetric Y；
- 最接近的 symmetric Y 仍因 residual 高于 `0.02` 而拒绝；
- 旧 3D transmission、reflection、closure、radiation 和 insertion loss 的输入功率定义无效，不得复用；旧 3D field、effective index、purity、runtime 和 memory 可独立保留。

当前工作树缺少原计划中的 literature-matrix 路径。S0 最终汇总已明确使用历史工作树的只读副本；后续报告必须继续披露这一来源，或在单独批准后建立新的文献证据，不能假装当前树中存在该矩阵。

S0 的负结果只适用于已测结构、参数范围、2D 模型和固定门槛。它不表示 Maxwell 方程无解，也不否定所有 splitter 几何。

S0 沿用归档中的 `accepted/rejected/failed/qualified design`。第 5 节新增的细分状态只对 S1 以后生效，不追溯重分类 S0，也不声称 S0 已通过新加入的 phase correction、field-overlap 或 geometry-representation 门。

## 4. 冻结物理和数值边界

### 4.1 公共物理基线

| 量 | 固定值 |
|---|---:|
| 长度单位 | `um` |
| 真空波长 | `1.55 um`，仅 S6 改变 |
| core index | `2.0` |
| cladding index | `1.44` |
| core epsilon | `4.0` |
| cladding epsilon | `2.0736` |
| 材料 | lossless、isotropic、nondispersive |
| 有限器件基准宽度 | `0.66 um`，仅明确声明的几何轴改变 |
| 全矢量截面基准高度 | `0.30 um` |
| 有限器件模型 | 2D scalar `Ez` |
| S2 以后有限器件端口搜索 | band 1–4 |
| 目标模式 | 最低阶目标前向传播模式 |

S1 请求八个全矢量截面模式；S3A 使用已有全矢量 driver 的声明模式数。它们与 S2–S7 的 2D scalar `Ez` 有限器件结果是不同问题。二者可以比较趋势和模式身份，但不得直接把全矢量 quasi-TE 数值等同于 2D `Ez` 数值。

### 4.2 三类场必须分开

1. 端口或截面 eigenmodes：`e_m`、`h_m`、`beta_m`、`n_eff` 和归一化信息；
2. 有限器件 driven scattering field：求解器保存的复 Maxwell 场；
3. Notes7 `Psi`：只有在源谱、模式占据、通道、相位和探测解释都声明后才可重建。

普通 Meep `Ez` 不是 `Psi`。本路线不默认重建 `Psi`；未重建时必须写 `Psi not reconstructed`。

### 4.3 稳定工作流能力边界

在不修改 solver 的前提下，当前已有正式证据或冻结入口的范围包括：

- 全矢量均匀截面的 slab、rectangle、triangle 和 uniform rectangular pair；
- 独立、版本化的 `bin/notes7-modes` 全矢量截面入口；
- 已归档研究使用过的 2D `Ez` path layouts、多端口、signed flux 和 band 1–4 模态分解；
- 轴对齐直引线上的 `+/-X` 或 `+/-Y` 端口；
- 每次一个 active input；低层 helper 可在外部提供全部 single-input columns 后组装 S 矩阵，但没有自动 full-S campaign 或全列资格流程。

稳定提交包含两个不同 FEM 入口，不能混淆：

- `bin/notes7-maxwell` 的冻结 FEMWELL adapter 只接受 `1b_slab_fem`、`1c_rectangular`、`1d_triangular` 和 `2a_uniform_pair`；
- S1 使用同一稳定提交中独立的 `bin/notes7-modes`。其机器能力表明确支持 `rectangular/circular/elliptical/polygonal/slot/ridge/multi_region`，并保存全矢量场、mesh、effective index、confinement、effective area、TE fraction、power error 和 eigenpair residual。

S1 不扩展前一个冻结 adapter，也不新增 FEM geometry backend。circle/ellipse 的边界使用入口中固定的 polygonalization；它们是该离散几何的结果，不冒充解析圆/椭圆边界。2D device backend 可表达 sampled width profiles，但 taper 和 width-representation stability 仍是 S2 待验证研究，不是既有证据。

当前正式范围不包括：

- 有限器件 TM/full-vector 传播；
- loss、dispersion、anisotropy、nonlinearity；
- 任意斜向端口；
- 同时多源；
- 自动无限优化；
- 未修正测量设计的 3D transmission/loss。

若现有工作流不能表达案例，分类为 `unsupported`。不得在研究执行中临时开发 backend。

允许的 campaign 层工作仅限：生成 case/manifest、冻结 lineage，以及从已有 raw bundle 进行只读后处理和汇总。任何对 `maxwell_solver`、`maxwell_device`、schema、geometry backend、端口模态分解或 normalization 的修改都不属于默认授权。若一个新门槛只能通过修改这些稳定组件实现，阶段必须在首个模拟前标为 `blocked`，等待用户另行决定。

## 5. 证据等级、状态和一次“模拟”的定义

### 5.1 证据等级

- `demonstration`：说明工作流能运行，不形成研究结论；
- `screening`：单一数值等级的物理探索；
- `converged`：固定物理几何通过规定的网格比较；
- `numerically-qualified`：同时通过网格、边界、监视面、停止条件、模态覆盖和几何表示检查；
- `function-qualified`：在 numerically-qualified 基础上达到运行前声明的器件功能目标。

低损耗、漂亮场图或单网格 accepted 都不能越级。

### 5.2 互斥结果状态

- `accepted`：该案例在声明的证据等级通过全部适用门槛；
- `rejected-physics`：求解和测量有效，但一个或多个预注册物理门（如有限器件的 power residual、purity 或器件功能）未通过；S1 的 eigenpair residual 和 normalization error 是数值质量门，不是负物理门；
- `grid-sensitive`：增加一个允许的精细等级后仍不收敛；
- `sensitivity-failed`：边界、监视面、停止条件或几何离散改变了结论；
- `measurement-invalid`：功率、方向、参考面、模态分母或 S 参数定义不成立，或 raw overshoot/decay/non-finite data 使性能量不可依赖；
- `failed`：程序或环境没有产生完整有效 bundle；
- `unsupported`：稳定工作流不能表达所需物理问题或几何。

这些状态不得合并。尤其不能把 `rejected-physics` 写成 `failed`，也不能从 `measurement-invalid` 的 bundle 提取受影响性能指标。

上面是封闭的 **bundle result status** 集合。`blocked` 只用于 stage/campaign decision，不是第八种 bundle 状态；它必须另带 `blocker_reason`。历史 WP-09 字符串 `blocked_measurement_design` 在新 ledger 中映射为 `decision=blocked`、`blocker_reason=measurement_design`，原历史标签仍原样保留在引用中。

### 5.3 运行计数

一次 solver invocation 产生一个独立 bundle，计为一次模拟。以下规则固定：

- 已有 bundle 的只读复用计零次；
- 生成 case、预检、哈希和汇总计零次；
- 完全相同输入的重试也计一次；
- 达到阶段硬上限后，无论结果好坏立即停止；
- 规格批准不等于运行授权；每个阶段需要单独的有限执行提示词和用户批准；
- 长时间模拟由独立执行窗口运行，总指挥窗口只负责冻结任务、接收结果和阶段决策。

## 6. 公共有限器件门槛

### 6.1 首次运行前的门槛能力预检

历史 workflow 已直接提供 residual、overshoot、decay、band ledger、corrected purity 和基本 convergence lineage。下列门不是现有通用资格器的既成能力：全部指标的跨网格 drift、reference-plane phase correction、跨网格 complex-field overlap、geometry-representation sensitivity、`decay_by` OFAT lineage 和完整 S-matrix qualification。

因此，每个阶段必须在首个模拟前用已有 bundle 做零模拟预检，证明所需后处理公式、字段、插值区域、相位规范和 lineage 检查可用。允许使用不修改稳定 solver 的阶段局部只读分析；若原始字段不足、定义不唯一或必须修改稳定组件，尚未运行的阶段写 `decision=blocked`，已具体生成但工作流无法表达的 case 才写 bundle status `unsupported`。不能通过删掉门槛继续运行。

`decay` OFAT 明确只改变 `solver.decay_by`；PML、padding、geometry、source、ports 和其余 solver fields 必须完全不变。跨网格 field overlap 必须在相同物理区域插值到公共坐标、按复内积消除一个全局相位后计算；若做不到则不授予包含该门的资格。

### 6.2 数值门槛

所有适用有限器件案例必须满足：

- `power residual <= 0.02`；
- corrected desired-mode purity `>= 0.95`；
- 不允许 raw transmission overshoot；
- `field_decay_ratio <= 0.001`；
- 所有 port 的 requested band 1–4 records、传播方向和 modal ledger 完整；
- evanescent bands 保留记录，但不进入 corrected purity 分母；
- unmonitored residual 未被独立测量为 radiation 时，只能称 residual/unmonitored power。

对 1x1，corrected purity 的分子是目标输出端口的目标前向模式功率，分母是该输出端口 band 1–4 的全部前向传播模式功率。对 1x2/2x2，aggregate corrected purity 的分子和分母分别对全部预先声明的 intended output ports 求和；每个端口的 purity 和 modal power 仍须单独保存。近似暗端口不能通过从分母删除而提高 purity。

“band 1–4 ledger 完整”只表示四个已请求 band 都有方向和传播/evanescent 记录，不证明 band 5 以上不存在。若 band 4 占 intended outputs 总前向传播功率达到 `1%`、模式身份接近截止，或独立 port-mode audit 发现更高传播 band，则不得声称全部传播通道已覆盖，相关 purity/bandwidth 资格停止。

网格比较门槛为：

| 量 | 相邻最高两级允许变化 |
|---|---:|
| transmission、reflection、purity、residual、split fraction、imbalance | `<= 0.02` |
| insertion loss | `<= 0.05 dB` |
| 参考面一致的 phase | `<= 0.05 rad` |
| 相位对齐复场 overlap | `>= 0.98` |

OFAT 数值敏感性门槛更严：所有非相位量的变化 `<= 0.02`；其中 insertion loss 按 `0.02 dB` 判断。PML、padding 和停止条件的 corrected phase 变化 `<= 0.05 rad`。监视面移动先用端口 `beta * Delta x` 修正传播参考面，相位残差再要求 `<= 0.05 rad`。

几何表示敏感性要求非相位变化 `<= 0.01`、insertion-loss change `<= 0.01 dB`、corrected phase change `<= 0.05 rad`、field overlap `>= 0.99`。

只有声明目标为 50:50 的 splitter 才使用 `imbalance <= 0.02` 作为功能门。非对称器件必须在运行前声明目标功率比例；不得根据结果倒推目标。

## 7. S1：全矢量截面形状图谱

### 7.1 物理问题

在相同高折射率总面积和材料下，不同截面形状怎样改变模式？这些差异是否大于网格、计算域和有限元阶次带来的不确定度？

### 7.2 零模拟 capability preflight

S1 只使用稳定提交中的独立入口 `bin/notes7-modes` 和 `maxwell-2d` 锁定环境。首个 eigensolve 前必须：

1. 运行只读 `capabilities`，确认七种需要的 geometry kinds，以及 effective index、propagation constant、mode fields、confinement、effective area、polarization fraction 仍标为 supported；mesh、power error 和 eigenpair residual 不由这一步背书；
2. 对下列七个 case 全部运行 `check`，只据此确认 schema 可序列化、primitive geometry valid 和 multi-region non-overlap；不得声称 `check` 已生成 mesh 或验证 domain containment；
3. 由只读 campaign preflight 独立计算 nominal/realized area、region bounds 与 domain containment，并验证 mesh/order/domain 数值字段；
4. 冻结 generic artifact reader、phase-fix、mode-overlap 和旧 1C 比较规则，但不声称旧 1C bundle 已验证另一个 producer 的字段格式；
5. 确认 producer commit、solver-source digest 和 `requirements-linux-2d.lock` hash 写入 manifest。

任何一项失败则 S1 stage 写 `decision=blocked` 和具体 `blocker_reason`，模拟数为 0；不得修改 `maxwell_modes` workflow 来解除阻塞。

### 7.3 一个同入口锚点和六个新截面

总高折射率面积固定为矩形基准面积

`A0 = 0.66 * 0.30 = 0.198 um^2`。

1. **同入口 rectangle anchor：** `0.66 × 0.30 um`，用于确认 generic workflow 与既有 1C 的可比性，不覆盖旧 1C；
2. **圆形：** `r = sqrt(A0/pi) ~= 0.251 um`；
3. **椭圆：** `rx/ry = 0.66/0.30 = 2.2` 且 `pi*rx*ry=A0`，即 `rx ~= 0.372 um`、`ry ~= 0.169 um`；
4. **梯形 polygon：** 高 `0.30 um`，上底 `0.52 um`，下底 `0.80 um`；
5. **slot：** 两条 `0.33 × 0.30 um` rails，edge gap `0.10 um`；
6. **ridge：** `0.90 × 0.10 um` base 加居中的 `0.54 × 0.20 um` ridge；
7. **多区域 hybrid：** `0.44 × 0.30 um` rectangle 与面积 `0.066 um^2`、半径约 `0.145 um` 的 circle，edge gap `0.10 um`，两区域均为 `n=2.0`。

六个新形状的 nominal high-index area 都是 `A0`。circle/ellipse 的实际 polygonalized area 及其相对误差必须保存；nominal/realized mismatch 超过 `0.1%` 时，不作 equal-area 排名。现有 triangle 和 uniform pair 仍作为只读背景锚点。七个本阶段 case 都请求八个全矢量模式，并用场 overlap 追踪同一几何在不同数值等级的模式身份，不能用原始 mode index 代替追踪。

### 7.4 数值阶梯和预算

基准域为 `4 × 4 um`、order 1。每个截面使用三组 core/cladding mesh size：

- `0.10 / 0.20 um`；
- `0.075 / 0.15 um`；
- `0.05 / 0.10 um`。

七个截面三网格共 21 次。随后每个截面在最细网格做一次 `6 × 6 um` domain 检查，共 7 次；slot 和 ridge 各做一次最细网格 order 2 检查，共 2 次。计划数为 30。

运行顺序还有一个内部硬门：rectangle anchor 的三网格和 domain check 必须先完成。首个成功 anchor bundle 先验收 generic producer 自己的 `input/environment/mesh/fields/result/log/manifest` 合同、单位、power error、eigenpair residual 和 phase-fixed overlap；旧 1C 只在此后作为独立物理比较。principal mode 除第 7.5 节门槛外，还须与既有 1C `n_eff=1.5129597347474169` 的 absolute difference `<=0.003`。失败时 S1 最多在这 4 次后停止，其余六形状不运行；旧 1C baseline 不受影响。

按最大 normalized gate use 选择最多两个几何：上限型指标使用 `observed/limit`，field overlap 使用 `(1-overlap)/(1-0.98)`，取各门最大值并按 case ID 破除并列。dominant margin 来自 mesh comparison 时只加一个更细网格，来自 domain comparison 时只加一个更大域，二者不能同时增加，共最多 2 次；全阶段最多两次完全相同配置重试。硬上限仍为 **34 次**。

### 7.5 通过和停止条件

每个被报告为稳定的模式必须满足：

- bound-mode 条件成立；
- `abs(Im(n_eff)) <= 1e-8`；
- eigen residual `<= 1e-8`；
- power normalization error `<= 1e-6`；
- mesh/domain `abs(Delta n_eff) <= 1e-4`；
- field overlap `>= 0.98`；
- effective-area relative drift `<= 1%`；
- confinement drift 和 TE-fraction drift 各 `<= 0.01`。

跨形状 equal-area 差异一律用所有 case 共有的 `d6-fine` tracked-principal `Re(n_eff)` 作为中心值；每侧经验 sensitivity envelope 至少为 `1e-4`，并取该 track 所有适用原始 mesh/domain/order 比较和任何 rescue 比较中 `abs(Delta n_eff)` 的最大值。被 rescue 取代的原失败 pair 仍进入 envelope，不得只保留 rescue 后的小漂移。该 envelope 是保守的经验分辨率，不是严格误差上界。

固定 `mode_count=8,n_guess=1.7` 是局部 shift-invert 搜索窗，不是全谱扫描。因此，若返回的八个本征对中没有 bound mode，只能记录 `no-bound-found-in-requested-eight`；在没有额外谱覆盖证明时，该案例为 `unsupported`、reason=`spectral-coverage-insufficient-for-no-bound`，相关“无 bound mode”与完整模式数问题均为 `inconclusive`，不能称为有效负物理结果。若返回 bound mode，则稳定性资格只覆盖这次返回的 bound tracks，并必须写 `modal_coverage=search-window-limited`，不得声称物理总模式数。S1 的有限但越门 eigenpair residual、`Im(n_eff)` 或 power-normalization error 归为 `measurement-invalid`，不得归为 `rejected-physics`。若几何 unsupported，不得替换。一个额外数值等级后仍不稳定则停止该几何。isolated hybrid components 的模式不得被误写成单一连接波导的模式。

永久目录：`/home/guoba/projects/summer-research/maxwell-results/progressive-s1-cross-sections/`

## 8. S2：新的单波导路径类型

### 8.1 物理问题

在固定材料、端点和引线约束下，C1 曲率跳变、尖角和明确的宽度渐变分别怎样改变有限器件的 Maxwell 场和传播性能？除 taper 明确改变宽度剖面外，guide width 固定。

### 8.2 三个案例

1. **cubic smoothstep S-bend：** `x(t)=12t`、`y(t)=3t^2-2t^3`、`0<=t<=1`；输入 lead 从 `(-8,0)` 到 `(0,0)`，输出 lead 从 `(12,1)` 到 `(20,1)`，监视面位于 `(-6,0)` 和 `(18,1)`。它在端点一阶斜率为零，但二阶导数非零，连接 straight lead 时曲率不连续；它是有意的 C1 对照，不称 C2 smooth bend。它与已有 matched-endpoint sine、quintic、spline 比较。
2. **polygon dogleg 负对照：** centerline `(0,0)->(4,0)->(8,1)->(12,1)`，保持明确尖角，不平滑；同样的 leads、端点和 monitor convention；`minimum_radius_um` 不写入数值 `0`，而报告为 `not enforced/unavailable for sharp polygon`。
3. **对称宽度 taper pair：** 直线 active length `12 um`，宽度 `0.66 -> 0.90 -> 0.66 um`；每个半段使用 `q(u)=10u^3-15u^4+6u^5` 平滑变化，端点一阶和二阶导数为零。

除明确的路径或宽度轴外，材料、波长、PML `1.0 um`、padding `1.5 um`、`solver.decay_by=0.001`、band 1–4、源和端口定义全部冻结；对应 observed `field_decay_ratio` 仍须 `<=0.001`。

三种几何必须在零模拟 preflight 中序列化为现有 schema：cubic 使用 polynomial samples，taper 使用逐样点 `width_um`，dogleg 使用显式 polygon/straight-segment union。preflight 必须从实际 case 证明 path continuity、width positivity、lead uniformity、port sample indices、outward normals、source/monitor-to-device distance 和 PML clearance。若需要新增 schema 或 geometry primitive，案例为 `unsupported`，不修改 backend。

### 8.3 数值阶梯和预算

- 三个案例分别运行 R10/R14/R18：9 次；
- 通过三网格的每个案例运行 7 个 R18 OFAT：PML `0.8/1.2 um`、padding `1.2/1.8 um`、output monitor `-0.5/+0.5 um`、`solver.decay_by=1e-4`，最多 21 次；
- smoothstep 和 taper 的几何采样为 baseline 257、low 129、high 513；新增 low/high 共 4 次；
- dogleg 在 R18 做两个现有 schema 可表达的物理等价性检查，共 2 次：相对 x 轴的 y-mirror，以及交换输入/输出后的 x-reversed reciprocal case。比较前将场坐标和端口标签映射回 baseline。它们检验镜像/反向一致性，不声称是 subpixel grid-origin test；稳定 backend 没有 grid-origin control，因此不要求也不暗中实现半像素平移。

计划数最多 36。每个主案例网格不稳定时只允许一个 R22，共最多 3 次；全阶段最多两次完全相同配置重试。硬上限为 **41 次**。

### 8.4 通过和停止条件

使用第 6 节全部公共门槛。dogleg 的高损耗或强 residual 若数值稳定，是有效负对照。任何 port 被散射区污染、modal coverage 不完整、传播方向错误或 geometry representation 不稳定，均停止该案例，不通过移动端口或平滑尖角来补救。

永久目录：`/home/guoba/projects/summer-research/maxwell-results/progressive-s2-single-waveguide/`

## 9. S3：失谐、非对称和变间隙双波导

### 9.1 物理问题

两波导宽度失谐、几何不对称和沿程变化的 gap 怎样改变局域模式、超模、功率交换、输出比例和多端口散射？

### 9.2 四个研究对象

#### A. 全矢量均匀模式块

- isolated guide A：复用已有 `0.66 × 0.30 um` rectangle；
- isolated guide B：新增 `0.60 × 0.30 um` rectangle；
- unequal pair：宽度 `0.66/0.60 um`、高度 `0.30 um`、edge gap `0.40 um`、center separation `1.03 um`。

报告 `beta_A`、`beta_B`、detuning、supermode splitting、场权重；只有 localized-basis 变换数值可辨识时才报告 `kappa` 和 maximum transfer。全矢量结果不与 2D `Ez` 器件数值直接等同。

该模式块只能通过现有 `1c_rectangular`/`2a_uniform_pair` 冻结 driver 的受支持参数 overlay 执行，不建立通用截面 backend。零模拟 preflight 必须先证明 `0.60 um` width、width mismatch、gap、mesh/domain/order 字段均被 driver 接受，并确认一次 invocation 的计数语义；任何字段被拒绝时，S3A 标为 `unsupported`，不修改 adapter。

#### B. 非对称宽度 conventional 4-port DC

- guide A/B width：`0.66/0.60 um`；
- coupling edge gap：`0.40 um`；
- constant coupling length：`6 um`；
- approach/departure 各 `12 um`，使用 quintic transition；
- far centers：`-2.53/+2.53 um`；
- coupling centers：`-0.515/+0.515 um`；
- 坐标固定为 input leads `x=-8..0`、approach `0..12`、coupling `12..18`、departure `18..30`、output leads `30..38 um`；输入/输出 reference planes 为 `x=-6/36 um`；
- 四个轴对齐 straight-lead ports；固定长度，不按网格重调。

#### C. 对称 varying-gap 4-port coupler

- 两条宽度均为 `0.66 um`；
- far center separation `5.06 um`；
- minimum center separation `1.06 um`，即 minimum edge gap `0.40 um`；
- `12 um` quintic approach 加 `12 um` mirrored departure；
- 坐标固定为 input leads `x=-8..0`、approach `0..12`、departure `12..24`、output leads `24..32 um`；reference planes 为 `x=-6/30 um`；
- 没有 constant-gap plateau。

在没有慢变/非绝热证据前，它只称 `varying-gap coupler`，不称 adiabatic coupler。

#### D. 非对称 1x2 Y

- input/output width `0.66 um`；
- branch length `14 um`；
- upper endpoint offset `+1.30 um`；
- lower endpoint offset `-0.78 um`；
- output separation `2.08 um`；
- input lead 为 `(-8,0)->(0,0)`；upper/lower branch centerlines 从 `(0,0)` 分别到 `(14,1.30)` 和 `(14,-0.78)`，使用 quintic；output leads 延伸到 `x=22 um`；reference planes 为 `x=-6/20 um`；
- 显式 connected-throat polygon 为 `x=-0.5..+0.5 um`、`y=-0.33..+0.33 um`，必须同时与 input path 和两条 branch buffers 正面积重叠；
- 所有 output leads 和 ports 均轴对齐。

该案例研究不对称输出，不预设 50:50 目标。

三个有限器件都必须在零模拟 preflight 中生成完整 machine-readable paths/polygons/ports，并从实际 case 验证 access-to-coupling overlap、connected throat、branch/lead continuity、uniform monitor neighbourhood、outward normals、reference-plane distance 和 PML clearance。稳定代码没有自动 full-S campaign；每个 source column 的 case、role transformation、phase gauge 和 assembly manifest 都必须在运行前冻结。若这些只可通过修改 backend/schema 完成，则相应对象 `unsupported`。

### 9.3 数值阶梯和预算

模式块：isolated `0.60 um` 三网格加 domain 检查；unequal pair 三网格、domain 和 order 检查，共 9 次。

有限器件：两个 coupler 使用 R14/R18/R22；Y 使用 R10/R14/R18，共 9 次。通过网格的每个器件运行 S2 同样的 7 个 OFAT，最多 21 次。所有输出 monitor 必须在 near/far variant 中同步移动。centerline sampling 使用 baseline 385、low 193、high 769，新增 low/high 共 6 次。

稳定案例在最高已接受分辨率补全 **physical-port band-1 channel matrix**：两个 4-port 对象各补其余三个输入列，共 6 次；3-port Y 补其余两个输入列，共 2 次，最多新增 8 次。每一列是一个新的 single-input case：被激励端口改为唯一 `active_input`，其他物理端口角色和 normals 同步重标；每列仍保存所有输出的 requested band 1–4 ledger。

这 8 次只形成结构完整的 **single-grid screening S matrix**。它可检查明显的 passivity/reciprocity 问题，但没有证明新增列的网格和 OFAT 稳定性，因此不能称 `numerically-qualified full S matrix`，也不能仅凭它让器件进入完整全端口功能资格。

模式块最多两个额外数值等级；两个 coupler 各最多一个 R26，Y 最多一个 R22；全阶段最多两次完全相同配置重试。

`9 + 9 + 21 + 6 + 8 + 5 + 2 = 60`，硬上限为 **60 次**。

### 9.4 附加多端口门槛

对 single-grid screening S matrix，以下只作为诊断门：

- maximum singular value `<= 1.02`；
- power reciprocity difference `<= 0.02`；
- 消除统一端口相位规范后，complex reciprocity difference `<= 0.02`。

这里的 4x4 或 3x3 矩阵只包含每个物理端口的 band-1 propagating channel，不是 band 1–4 全通道 S 矩阵。isolated `0.60 um` guide 若无稳定 bound mode，只阻止非对称宽度 DC 的器件声明。screening S 失败时可保留有效的单输入场和功率数据，但不能声称可靠完整多端口响应。性能差但数值稳定仍是有效负结果。

S3 最多选择一个 2x2 和一个 1x2 对象进入后续阶段。

永久目录：`/home/guoba/projects/summer-research/maxwell-results/progressive-s3-two-waveguide/`

## 10. S4：单参数规律

### 10.1 物理问题

当一次只改变一个几何参数时，物理变化是否显著大于数值不确定度，并能否在有限范围内形成可复现规律？

### 10.2 入选和冻结方法

最多选择四个族：一个 S1 截面、一个 S2 单波导、一个 S3 2x2、一个 S3 1x2。入选对象必须 measurement-valid、converged、geometry-representation stable；它可以是性能良好对象，也可以是稳定负物理对象。若任何上游家族以 `decision=blocked` 或没有 eligible object 结束，相应 S4 族自动省略且预算缩小，不能用另一族补位。

在运行前生成不可变 `stage-entry-selection.json`。对候选的固定指标列表计算：

`Q = max_k(abs(metric_candidate_k - metric_anchor_k) / max(numerical_uncertainty_k, reporting_floor_k))`。

每类选择最大 `Q`，而不是最低 loss。截面指标为 `n_eff`、effective area、confinement、TE fraction；有限器件指标为 transmission、residual、purity、insertion loss、corrected phase，以及适用的 split fraction。phase 只有在相同 reference-plane convention 下做 `beta*Delta x` 修正后才进入 `Q`，否则记为 unavailable。若并列，选择数值不确定度较小者；仍并列则按 case ID 排序。

`Q` 的逐指标 reporting floor 固定为：`n_eff=1e-4` absolute；effective area `=1%` relative；confinement 和 TE fraction `=0.01` absolute；transmission、reflection、residual、purity、split fraction 和 imbalance `=0.02` absolute；insertion loss `=0.05 dB`；corrected phase `=0.05 rad`。numerical uncertainty 使用同一单位的最高两级绝对差，effective area 使用相对差，因此不同单位不会直接相加。

比较锚点固定如下：S1 使用现有 equal-area `0.66 × 0.30 um` rectangle；S2 的 cubic/dogleg 使用 matched-endpoint `b-sine-l12-o1`，taper 使用 straight；S3 的 2x2 使用 S0 的 `c-dc-g0p5-m1p3` 作为已归档同拓扑参照。S3 只有一个新 1x2，因此它只需通过 eligibility gate，不用与 2x2 或 MMI 排名。锚点只用于信息量选择，不把不同几何称为严格等价性能比较。

每族只启用一个预定义参数轴：

| 入选家族 | 参数轴 |
|---|---|
| circle | radius |
| ellipse | constant-area aspect ratio |
| trapezoid | constant-area top/bottom-width ratio |
| slot | rail gap |
| ridge | ridge/base width ratio，保持总面积和总高度 |
| hybrid | region edge gap |
| cubic S-bend | offset，固定 `L=12 um` |
| dogleg | lateral offset，固定 x coordinates |
| taper | peak width |
| asymmetric-width DC | width mismatch，固定平均宽度、gap 和 length |
| varying-gap coupler | minimum gap |
| asymmetric Y | upper/lower offset ratio，固定 separation 和 branch length |

参数值固定为 `0.75, 0.875, 1.0, 1.125, 1.25` 倍 S1–S3 中央值。任何无效点在求解前标为 `unsupported`，不补点。中央点复用。

几何映射也固定：ellipse 令 aspect ratio 为 `r`，`ry=sqrt(A0/(pi*r))`、`rx=r*ry`；trapezoid 固定高度 `0.30` 和 `top+bottom=1.32 um`，令 `top/bottom=r`；ridge 固定两层高度和总面积，令 `ridge_width/base_width=r`，所以 `base_width=A0/(0.10+0.20*r)`；asymmetric-width DC 固定平均宽度 `0.63 um`，令 width mismatch 为 `delta`，两宽度为 `0.63+delta/2` 与 `0.63-delta/2`。asymmetric Y 令 `r=upper_offset/abs(lower_offset)`、固定 `S=2.08 um`，则 `upper_offset=S*r/(1+r)`、`lower_offset=-S/(1+r)`。其他表中参数直接缩放，未声明的几何量全部不变。

### 10.3 数值程序和预算

每个新参数点使用所属家族的三个正式数值等级。最多四个族，每族四个新点，因此最多 `4*4*3=48` 次。每族最多一个参数点增加一个精细等级，共 4 次；全阶段最多两次完全相同配置重试，硬上限为 **54 次**。每省略一个上游族，对应上限减少 13 次；不得把省下的预算挪给更多参数点。

### 10.4 规律声明门

对每点用最高两级差异估计数值不确定度。只有相邻点或端点物理变化大于 `max(3*numerical uncertainty, reporting floor)`，且趋势在各网格保持，才声明 resolved parameter effect。

模式交换、截止或传播通道变化处必须分段，不跨段拟合。最多使用单调、二次或明确的 coupled-mode/curvature scaling；不进行自动优化，不增加点，不把五点拟合外推到范围外。效应小于不确定度时结论是 `unresolved within tested range`。

永久目录：`/home/guoba/projects/summer-research/maxwell-results/progressive-s4-parameter-laws/`

## 11. S5：正式数值资格审查

### 11.1 物理问题

从参数规律中选出的代表器件，是否对边界、监视面、停止条件和激励方向都稳定，并且是否达到运行前定义的器件功能？

最多选择一个 1x1、一个 2x2 和一个 1x2。选择规则及功能目标写入不可变 `qualification-selection.json` 后才能运行。

### 11.2 资格程序和预算

每个候选的 intended active input 运行 S2 的七项 OFAT；完全相同几何已经有合格 OFAT 时直接复用。最多只有两个新几何消耗完整七项 OFAT；若要审查第三个候选，它必须是已经具有可复用七项 OFAT 的 S2/S3 原始几何。

S3 的补充列只有最高分辨率。若 2x2/1x2 候选恰好是未改变的 S3 原始几何，S5 可为其余输入列各补一个中间分辨率，最多 5 次，使 band-1 S matrix 的每列至少具有两个网格。若候选是 S4 的非中央新几何，预算不支持全列 S，资格必须明确限制为 intended-input response。

即使每列已有两网格，只有 intended input 做了完整七项 OFAT；因此可以称 `converged band-1 S matrix`，不能称 `all-column numerically-qualified S matrix`。完整全端口资格需要以后单独预注册的 all-column sensitivity budget。

1x1 如缺少反向激励，最多补一次。对 converged S 中 reciprocity error 最大的列，最多增加两个第三网格交叉检查。

- 最多两个新候选 × 7 OFAT = 14 次；
- 最多五个 complementary-input 中间网格 = 5 次；
- 最多一个反向激励 = 1 次；
- 最多两个 S-column 第三网格交叉检查 = 2 次；
- 全阶段最多两次完全相同配置重试；
- 硬上限为 **24 次**。

1x1 的功能是目标模式的稳定单通道传输：若 selection record 没有增加设计专属 loss/phase 上限，则公共 residual、purity、overshoot、decay 和稳定性门就是它的完整功能门，insertion loss 只用于排序而不事后设线。对称 splitter 可为 intended input 预注册 50:50；非对称 splitter 的 intended-input 目标比例必须来自运行前的模式/几何假设。若没有可辩护的目标，只能授予 `numerically-qualified intended-input response`，不能授予 `function-qualified intended-input response`。任何这些标签都不自动升级为 all-port/full-S qualification。

任何一项 OFAT 失败即停止该对象的资格升级，不通过改变结构或阈值补救。

永久目录：`/home/guoba/projects/summer-research/maxwell-results/progressive-s5-qualification/`

## 12. S6：理想化波长响应

### 12.1 物理问题

在几何固定、材料折射率人为保持常数时，参考直波导和合格器件的 Maxwell 解及性能怎样随真空波长改变？

为保证每个波长都有网格证据，对象缩减为直波导和最多两个 S5 候选，优先一个 1x1 和一个具有 intended-input qualification 的 splitter。离散波长固定为：

`1.45, 1.50, 1.55, 1.60, 1.65 um`。

除中心波长外，材料仍使用 `n_core=2.0`、`n_cladding=1.44`。source 的 fractional bandwidth 固定为稳定 baseline 的值，因此 absolute frequency width 随中心频率缩放；其他 source 设置不变。每个波长独立求中心频率结果；不得把一次宽带脉冲未经验证地解释成完整光谱。

### 12.2 数值程序和预算

- 最多三个对象，每个对象的五个波长全部运行所属家族的中间和最终两个网格；
- 每个对象共有 10 个两网格结果。只有 `1.55 um` bundle 除 wavelength/resolution 外在 geometry、ports/roles、requested bands、reference planes、source、boundaries、measurement definition、solver commit 和 environment lock 上完全相同且 measurement-valid，才可复用两个等级；每个入选对象必须在 stage-entry audit 中证明这两个 exact-match bundles，故新增 8 次，最多三个对象新增 24 次；
- 每个对象在数值不确定度最大或模式身份最接近变化的一个波长最多增加第三网格，共 3 次；
- 全阶段最多两次完全相同配置重试；
- 硬上限为 **30 次**。

计划使用 `24+3+2=29` 次，30 是不可突破的绝对上限，剩余一格不用于增加对象或波长。缺少任一 exact-match 中心 bundle 的对象不入选，不能用近似 S0 case 顶替。每个波长必须通过公共物理门和两网格比较。对 splitter，本阶段结论仅适用于 S5 已资格的 intended input。模式身份连续且 reference-plane gauge 一致时才展开 phase 和估计群时延；否则 phase/group delay 报告 unavailable。模式出现、消失、requested band 4 功率达到输出前向功率的 `1%`，或 port audit 显示 band 5 以上传播时，在该处停止连续带宽声明。

带宽只能定义为离散测试点中连续满足预注册功能目标的区间。由于材料无色散，本阶段结果必须称“固定介电常数模型的波长缩放”，不能称真实 SiN/SiO2 色散带宽。

永久目录：`/home/guoba/projects/summer-research/maxwell-results/progressive-s6-wavelength/`

## 13. S7：确定性几何容差

### 13.1 物理问题

已经合格或数值可靠的器件，对有限的几何制造偏差是否敏感？

为保证每个扰动本身都有网格证据，最多两个候选，优先一个 1x1 和一个 splitter。每个候选最多三个参数轴，每轴只有正负两个扰动：

| 拓扑 | 参数扰动 |
|---|---|
| 1x1 | common width `+/-0.02 um`、active length `+/-0.10 um`、lateral offset `+/-0.05 um` |
| 2x2 | common width `+/-0.02 um`、minimum/constant gap `+/-0.02 um`、coupling length `+/-0.10 um` |
| 1x2 | common width `+/-0.02 um`、output separation `+/-0.05 um`、branch length `+/-0.10 um` |

具体几何变换在运行前写入 `tolerance-matrix.json`。一次只改变一个轴，中央结果复用，不组合误差。

若某候选没有表中的某个有物理意义的轴，例如无 lateral offset 的纯 straight taper，则省略该轴并缩小预算，不用另一个参数替换它。

### 13.2 数值程序和预算

- 最多 `2 candidates * 3 axes * 2 signs * 2 grids = 24` 次；每个扰动都运行所属家族的中间和最终两个网格；
- S5 的不确定度只用于选择报告尺度，不能替代扰动几何自己的两网格证据；
- 全阶段最多两次完全相同配置重试；
- 硬上限为 **26 次**。

所有扰动必须通过公共测量门。splitter 容差结论只针对预注册 intended input，除非另有全列证据。只有整个预注册扰动集合仍满足目标，才称 `robust over the tested deterministic perturbations`。没有概率分布、工艺相关性或随机粗糙度时，不报告 fabrication yield。

永久目录：`/home/guoba/projects/summer-research/maxwell-results/progressive-s7-tolerances/`

## 14. S8：条件式 3D

### 14.1 当前状态

S8 当前预算为 **0**，本规格批准不授权任何 3D 模拟或 solver 修改。

3D transmission/loss 的进入条件是：

1. 用户另行批准 3D 预算；
2. source 位于 closed accounting volume 外；
3. source 下游、device 上游有独立 input accounting plane；
4. 保存 signed input flux 和 forward/backward modal amplitude/power；
5. reference 和 device 使用一致、可审计的归一化；
6. straight waveguide 先通过三网格及 PML/padding/monitor/decay sensitivity。

如果现有 3D 工作流无法表达正确测量设计，新 stage ledger 写 `decision=blocked`、`blocker_reason=measurement_design`，并在历史引用中保留既有 WP-09 标签 `blocked_measurement_design`。任何实现或 backend 修改必须作为单独、明确授权的技术任务，不能隐藏在研究运行中。最多允许两次预先设计的测量方案资格尝试；仍不成立则停止整个 S8。

### 14.2 未来单独批准后的顺序和上限

1. 3D straight；
2. straight 通过后，3D `b-sine-l12-o1` 或届时书面批准的最终 1x1 候选；
3. 前两者通过且确有 2D function-qualified splitter 时，最多一个 3D splitter。

每个对象最多十次：三网格；六个最高网格 OFAT（PML low/high、padding high、monitor near/far、stricter decay）；一个反向/reciprocal excitation。splitter 的这一额外激励只检查一个预注册 reciprocal column，不构造完整 3D S matrix。未来单独批准后的总硬上限为 **30 次**。没有合格 splitter 时，第三项不运行。

2D 与 3D 绝对 loss 不要求相等；比较重点是模式、场结构、趋势、排序和变化机制。旧 3D 的无效功率指标不得作为 baseline。

未来永久目录：`/home/guoba/projects/summer-research/maxwell-results/progressive-s8-3d/`

## 15. S9：综合和归档

S9 不运行模拟。它建立追加式总结，不覆盖 `final-2d-summary`。

永久目录：`/home/guoba/projects/summer-research/maxwell-results/progressive-s9-synthesis/`

必须包含：

- `results-index.csv`：旧证据引用与全部新 bundle 索引；
- `stage-ledger.csv`：每阶段授权、实际运行数、剩余预算和结论；
- `rejection-ledger.csv`：互斥状态及原因；
- `convergence-summary.csv` 和 `sensitivity-summary.csv`；
- 截面、路径、双波导、参数、波长和容差图谱；
- 场图及模式身份追踪图集；
- dimensionless relations 及适用范围；
- comparison-equivalence table 和文献比较；
- 中文研究总结和英文完整报告；
- 缺失证据清单。

没有归档的 footprint、真实 curvilinear path length、minimum radius、phase 或 eigenmode arrays 必须写为 unavailable，不能从图片反推。未正式完成时继续写 `Psi not reconstructed`。

## 16. 全局失败决策树

下列 `power residual/purity/器件功能` 分支适用于 S2 以后有限器件；S1 截面本征问题的 eigenpair residual、normalization 和有限谱窗状态严格按第 7.5 节分类，不套用有限器件的 `rejected-physics` 分支。

```text
配置、端口、模式账本和源码身份是否完整？
  否 -> measurement-invalid 或 unsupported；不运行或停止
  是
   |
求解是否产生完整 bundle？
  否 -> 完全相同配置最多重试一次
        再失败 -> failed
  是
   |
守恒、方向、参考面和模态覆盖是否有效？
  否 -> measurement-invalid；禁用受影响性能指标
  是
   |
每个网格的 raw overshoot/decay/finite-data 门是否通过？
  否 -> measurement-invalid；不使用该层性能量
  是
   |
每个网格的公共 residual/purity 和预注册功能门是否通过？
  否 -> 记录该层 rejected-physics；完成已预注册网格阶梯以判断是否为稳定负结果，
        但不进入 OFAT、资格升级或后续参数加密
  是
   |
网格是否收敛？
  否 -> 只增加一个允许的精细等级
        仍不收敛 -> grid-sensitive
  是
   |
PML、padding、monitor、decay 和 geometry representation 是否稳定？
  否 -> sensitivity-failed；停止资格升级
  是
   |
是否达到运行前声明的器件功能？
  否 -> rejected-physics；保留为可信负结果
  是 -> accepted / qualified
```

公共停止规则：

- 同一测量定义在两个独立案例中失败时，视为公共 blocker，停止该阶段余下受影响案例；
- 每个案例最多一个额外数值等级；阶段另有更严规定时从严；
- 每个原始失败输入最多重试一次，并受阶段总重试额度限制；
- 不放宽阈值、不追加参数点、不替换几何、不按网格重调物理尺寸；
- 不因负物理结果修改 solver；
- 达到阶段硬上限即完成并停止，即使全部案例 rejected、failed 或 unsupported；
- 只有上一阶段的 entry criteria 通过并得到用户书面授权，才进入下一阶段。

`measurement-invalid` bundle 不得原地修补。未来若用户单独批准修正 port/reference/ledger 定义，必须产生新的 measurement definition、case fingerprint 和 baseline，消耗该阶段剩余预算；旧 bundle 的受影响指标永久保持不可比。它不是“完全相同配置重试”。

## 17. 阶段预算和授权边界

| 阶段 | 新模拟硬上限 | 当前是否授权运行 |
|---|---:|---|
| S0 已有证据 | 0 | 已完成 |
| S1 截面形状 | 34 | 否 |
| S2 单波导新几何 | 41 | 否 |
| S3 双波导 | 60 | 否 |
| S4 参数规律 | 最多 54；每缺一个 eligible family 减少 13 | 否 |
| S5 资格审查 | 24 | 否 |
| S6 波长 | 30 | 否 |
| S7 几何容差 | 26 | 否 |
| S8 3D | 当前 0；未来另批最多 30 | 否 |
| S9 综合 | 0 | 否 |

S1–S7 的长期理论新模拟上限为 `34+41+60+54+24+30+26=269`。若某个上游家族 blocked 或没有 eligible object，后续预算只能下降。这不是一次性额度；每次只批准一个阶段。近期首个可进入实施计划的物理阶段是 S1，最多 34 次，且必须先完成第 7.2 节零模拟 capability preflight。

## 18. 每阶段的数据和交付合同

每个运行阶段在首个 solver invocation 前必须冻结：

- 物理问题和可证伪假设；
- case IDs、案例数量和最大 solver invocations；
- 唯一允许改变的参数；
- 所有固定参数；
- solver commit、环境锁和依赖身份；
- ports、normals、reference planes、source、band search 和 normalization；
- acceptance gates、extra-level rule、retry rule 和 hard stop；
- 永久结果目录。

每阶段至少产生：

- immutable `campaign-manifest.json`；
- machine-readable case matrix；
- 每次 invocation 的 exact input、stdout/stderr、fields、metrics 和 file hashes；S1 类 eigenproblem 另存 eigenpairs、mesh、normalization 和 Poynting evidence；S2 以后适用时再强制保存 raw flux 与 port modal records；
- `results-index.csv`；
- `convergence-summary.csv` 或不适用声明；
- `sensitivity-summary.csv` 或不适用声明；
- `rejection-ledger.csv`；
- 中文阶段报告；
- `next-stage-decision.json`，值只能是 `advance`、`stop-complete` 或 `blocked`，并列出证据。

结果 bundle 不覆盖、不原地修订。报告发现错误时产生带 lineage 的新报告版本；原始数据保留。S1 采用单次原子 authoritative finalize，因此其终局 campaign 永不再写入：若终局报告发现错误，必须由用户另行批准一个 solver 预算为 0 的 report-correction campaign，显式引用原 terminal authority、analysis、raw bundles 和错误说明，发布新报告而不重开原 campaign 或新增 eigensolve。总指挥窗口收到执行结果后，先按第 5.2 节分类，只能提出是否提交下一阶段的证据化建议。只有用户能够书面授权运行、改变预算/门槛、选择下一阶段或解除停止；本规格的批准不能推定任何阶段已获运行许可。

## 19. 明确不做的事情

- 不开发自己的 Maxwell solver；
- 不创建新的 WP 编号体系；
- 不建立无限 review/fix/test 循环；
- 不运行 repository-wide pytest；
- 不安装无关 FEM、3D 或 optional dependencies；
- 不自动进行自由曲线优化、inverse design 或大规模随机 sweep；
- 不把 2D `Ez` 称为 full-vector quasi-TE；
- 不把 residual 自动称为 radiation；
- 不把 fixed-index wavelength study 称为真实材料色散；
- 不把确定性容差称为制造良率；
- 不自动进入 polarization、lossy material、dispersion、roughness 或 3D programme。

有限器件 TM/full-vector polarization、真实材料色散、吸收、各向异性、随机粗糙度和统计 yield 是后续独立研究方向。它们需要新的物理基线、数值资格和单独预算，不能悄然加入 S1–S9。

## 20. 书面规格通过后的下一步

本文件通过用户书面复核后，下一步只编写详细实施计划。实施计划首先定义 S1 的七个 machine-readable mode cases、零模拟 capability preflight、冻结清单、mode matching、产物检查和 34 次硬停止机制；不会在同一窗口启动长时间 eigensolve，也不会修改 `notes7-modes` 或任何稳定 solver 组件。
