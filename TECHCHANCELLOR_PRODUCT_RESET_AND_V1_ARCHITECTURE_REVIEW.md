# TechChancellor Product Reset / V1 Architecture Review

审查日期：2026-10-16（Asia/Shanghai）。代码基线：`28842793194e2c4bc8a8e71d429f5e334e8a040a`，master，审查开始时工作区干净。

**推荐定位：持续进化的个人能力系统。推荐架构：能力与任务为中心的本地模块化单体。**

TechChancellor 已有真实、值得保留的发现、隔离试验、有限范围激活和证据能力；它不是空壳。但是，当前更接近“有执行能力的技术情报与获取实验室”，还没有成为持续进入用户工作的个人能力系统。主要差距不是再缺一个 evaluator，也不是缺一个通用 package manager，而是：已有能力认知不完整、获取知识不能稳定复用、能力身份仍受仓库结构限制、任务消费没有自然入口、续新尚未形成可执行的组合管理。

近期 ADDITIVE 与 REPLACEMENT 的修正是有效进展，应保留。不能用历史错误否定已修复的代码；也不能用最近获得十个窄能力，证明自动增长、日常使用和更新换代都已成立。

本轮仅新增本报告。没有修改生产代码、数据库、任务定义、版本标签；没有发起 discovery、候选 trial、付费 API 或 Scheduler 运行；没有读取 secret；`D:\money = NOT ACCESSED / NOT SCANNED / NOT MOUNTED`。从本项目数据库读到的历史跨项目使用元数据，不代表访问那个项目。

## 阅读与证据说明

- **OBSERVED**：本轮读取的源码、Git、只读数据库、不可变收据、系统事件或实际页面直接支持。
- **INFERRED**：依据已观察的结构提出的产品/架构判断，不冒充运行结果。
- **UNKNOWN**：没有足够证据。尤其包括用户全部原生能力、节省的人工时间、自然自动增长比例、长期质量和下一次调度结果。
- **PROPOSED**：建议的新设计，尚未实现，不改变当前授权或能力状态。

数据库通过 SQLite `mode=ro` 读取并执行只读统计；`quick_check = ok`。审查遍历 66 个 Python 生产模块、51 个测试文件的结构和 458 个测试方法清单，并结合关键行为与真实故障作价值审查；不是逐个重新执行 458 个测试。测试结果沿用已核对的本轮开始前日志，具体边界见第 23 节。

源码证据以文末 E01–E24 为索引；个人运行证据以 R01–R09 为索引。数据库、日志和 OS 快照不是跨时刻原子快照：晚间 Radar 自然运行带来的变化单列，不能算本轮主动工作。

---

## 1. 当前产品真实状态

### 1.1 观察到的规模与成果

| 项目 | 当前事实 | 不能由此推断 |
|---|---|---|
| 版本 | Python 包仍标 `0.2.0`；当前代码已有大量后续本地迭代 | 已发布一个新的稳定产品版本 |
| 用户能力 | **14 项**带有限范围和实现的 AVAILABLE | 用户原来没有这 14 种能力，或全部已改善日常工作 |
| 基础设施 | **3 项**隔离、依赖构建、公共联网底座 | 3 项独立用户工作能力 |
| USED | **4 项**至少有历史真实使用依据 | 4 项近期活跃、反复复用，或使用率为 4/14 |
| 方法 | **2 项 ADOPTED METHOD**，7 项方法定义 | 7 项方法已采用，或两个方法在所有任务中有效 |
| 新近增长 | 10 月 14–16 日从 4 项用户能力增长到 14 项；9 项开发者推动批次，1 项由新自动路径在开发周期中激活 | 10 项均在没人推动时自然获得 |
| 自然增长证明 | `implemented=true`，`naturally_proven=false` | 没有功能，或已经完成无人值守闭环 |
| 当前健康 | `DEGRADED`，最新两项提醒是自然调度失败、任务上次非零结果 | 前台可打开就代表后台健康 |

14 项用户能力不是伪造安装记录：多项有实际原始上游调用、固定输入输出、容器清理和激活回执。问题在于这些证据支持的是**可选、窄范围工具能力**；不能升级成整仓库采用、最佳实现、自然自动化成功或长期用户价值。[E01, E04, E08, R01–R04]

### 1.2 后台的当前真实状态

OS 只读快照：**2026-10-16 22:08 CST**。

| Task | 最新自然链 | 当前结果 |
|---|---|---|
| Chancellor | 10:11:31 catch-up，事件 114 → 129 → 100 → 200；10:16:12 的 201 → 102；同一 instance `{5e146001-5f73-4ff1-a6fc-bc9d0d6b5ec6}` | action result `3221225786 / 0xC000013A`；wrapper 子进程 `-1073741510`、`NOT_COMPLETED`，不是 PASS |
| Radar | **本轮审查期间已有新的自然运行**：20:30:00 timer 107 → 129 → 100 → 200；20:30:47 的 201 → 102；instance `{c5f4149a-ffd3-45c4-835c-71926ef4806a}` | LastTaskResult=1；201 ResultCode=`2147942401`；扫描记录为 `SCAN_NOT_EVALUATED`，8 个搜索限流错误 |

Chancellor 已保留 `StartWhenAvailable=true`，当前 principal 为 Interactive、Limited，电池禁止启动/转电池停止均开启，IgnoreNew。下一自然计划为 10 月 17 日 03:30；Radar 为 10 月 20 日 20:30。**这些是机器可用性条件，不是可靠后台服务的承诺。** 本轮没有改它们，也没有以旧 missed schedule 解释新中断。谁触发了 10 月 16 日的控制中断仍为 UNKNOWN。[E17, R05]

**结论：产品功能有真实进展，但“持续无人值守获得能力”和“自然进入用户工作”都尚未被充分证明。** 这不是要求继续追 Scheduler blocker；它是 V1 产品承诺必须承认的现状。

## 2. 当前架构：概念先进，执行仍受旧骨架约束

```mermaid
flowchart TD
    G[GitHub query / Trending / Skills index] --> D[Radar 与 repository observations]
    F[单一 Claude 官方 feed] --> P[原生 signal packet]
    D --> B[Stage-B / packet queue]
    P --> B
    B --> L[legacy repository decisions / activation]
    B --> O[Opportunity JSON journal]
    O --> T[trial preparation / trial journal]
    L --> A[activation worker / repository active pointer]
    T --> A
    A --> C[Personal Capability Profile]
    C --> U[显式 task JSON / route-task / use-task]
    U --> X[独立 downstream consumption]
    X --> C
    C --> R[upstream checks / renewal advice]
    R --> B
    H[Gap 子系统] --> B
    H --> T
    L --> UI[多重 read model / Control Center]
    O --> UI
    C --> UI
```

值得保留的骨架：一个本地 Python 应用、SQLite、不可变 JSON 证据、既有 Windows 调度和隔离 executor。没有理由为产品重置先引入微服务、分布式消息、向量库或 agent hierarchy。

结构性债务在**权威分散与身份错位**：

1. repository、canonical candidate、legacy decision、activation、capability、Opportunity、trial journal、flow notes、active pointer 同时参与当前状态投影。
2. `implementation_capabilities` 已支持多对多，但 `activation_records` 主键仍是 repository；active pointer 仍是 `managed_capabilities/repo-{id}/active.json`；计划也是 `repo-{id}`。
3. worker 用仓库版本目录保留 source；同源同 pin 再保留不同 adapter 闭包可出现 `SCOPED_STAGING_CONFLICT`。概念上多个 slice，运行上一个仓库一个 active pointer，存在实质冲突。
4. 同一事实在 SQL、journal、flow notes 和多套 UI 标签之间投影，增益常靠新增兼容分支接起来。
5. 接近千行的 `capability_intelligence.py` 同时负责 schema、方法、状态、来源、freshness、迁移；831 行 worker 同时处理旧激活与新 scoped 路径。问题是职责与权威，不是行数本身。[E01–E05]

## 3. 当前能力账本：14 项用户能力与 3 项底座分开

以下是 profile 的全部 14 项用户能力。READY 表示现有受限入口和证据可供调用，不表示本轮重新试跑，也不表示全上游功能。

| 用户能力 / 当前实现 | 已验证、值得保留的最小范围 | USED 与使用入口边界 |
|---|---|---|
| 文档代码块提取 / Codedown | Markdown 按语言抽取代码文本，代码不执行 | USED；本项目文档交付。已接 text wrapper |
| 项目架构可视化 / Archify | 授权项目快照的架构、数据流和相关视图 | USED；历史外部项目架构工作。专用 skill/入口，通用 task router 不自动执行 |
| Skill 生态发现 / Composio index | 固定索引中候选链接提取与 Radar 语义消费 | USED；Radar 的真实发现流程。不是安装目录中所有技能 |
| HTML→Markdown / Turndown | 选定公开 HTML 的结构化文本转换 | AVAILABLE / NOT_USED；有 wrapper，无需为了统计造任务 |
| 规格变更恢复 / OpenSpec | proposal/spec/design/tasks 检查点移交、状态查询、fresh runtime 恢复 | AVAILABLE；未验证真实 Agent 宿主接入及实现质量 |
| 离线技能检索与栈组合 / AAS | 固定 2,689 技能目录完整性、正文、词法检索和 immutable stack | USED；两项目录输出进入实际扩张研究文档。2,689 不算用户能力数 |
| 持久会话与分支 / nanobot | 公开 JSONL 会话保存、恢复、分支和独立删除 | AVAILABLE；未接真实客户端、私有记忆或模型网关 |
| 有向图分析 / NetworkX | 已提供边列表上的 SCC、环、拓扑、加权路径与影响范围 | AVAILABLE；不能从源码自动抽出图，未验证全部科学模块 |
| 精确代数 / SymPy | 有界有理数矩阵、多项式演算、精确残差 | AVAILABLE；不等于任意表达式、ODE 和全部 SymPy |
| 布尔约束与优化 / LogicSolver | 布尔可行性及给定权重的最低成本分配 | AVAILABLE；不等于通用排程、整数规划、unsat core |
| 地理空间运算 / Turf | 公开经纬度的球面面积、距离、带孔多边形判断 | AVAILABLE；不含在线地图、全量 GIS 工作台 |
| 本地短音频转写 / Scrybe | tiny 模型、公开 PCM16 mono 16kHz WAV ≤25 秒的英文/普通话草稿分段 | AVAILABLE；长音频、噪声、口音、分离、逐词精准度未验证 |
| 公共论文资料包 / PaperLens | 原三家公开适配器的检索、来源身份、合并建议、引用邻域 | AVAILABLE；不等于论文质量判断、全文获取、全研究 Agent；保留窄兼容修正及用途限制 |
| 市场研究基准评分 / Tidelight | 对**已经人工裁决并标注**的研究事件作校验与指标聚合 | AVAILABLE；不判定事实真假，不提供新市场研究，不自动核查来源 |

其余三项为 `SECURE_THIRD_PARTY_EXECUTION_SANDBOX`、`BOUNDED_DEPENDENCY_EXECUTION`、`CONTROLLED_NETWORK_EXECUTION`，应留在系统运行能力中，不能进入“用户获得三种新工作能力”的叙事。

两个方法：

- `BMAD_VERIFICATION_LOOP`：完成声明前的证据与验证闭环。
- `EVIDENCE_CONDITIONED_SYNTHESIS`：同源证据归组、主要分歧、风险失效与重评条件区分；一次直接分析保留局部价值，不采用 TradingAgents orchestration。

**账本可信度与产品意义是两回事。** 4 个 USED 有依据，其中 Archify 有历史跨项目使用，另外三项主要服务本项目；不能说全部是自用，也不能说已经形成广泛外部生产消费。两个方法有 qualifying evidence，但近期使用频率和跨任务收益 UNKNOWN。

14 项中有 10 项新近获得；它们都不是“换一个 GitHub 名字”这么简单。但本机已有 Codex 原生工具、插件、技能和常用工作流未被完整纳入 profile。**新进入 PTI 账本 ≠ 对用户绝对新增。** 特别是技能检索、图计算或转写，需要区分“新增可复现的本地调用路线”与“用户首次能做这类事”。不因此撤销现有 AVAILABLE，也不继续按纯数量庆功。[E04, E06, E12, R01–R04]

## 4. 当前 Discovery 漏斗与盲区

### 4.1 实际入口

当前自动路径以 GitHub 为主体：8 个 mature query 带 `stars:>100`，10 个 frontier query 没有最低 Star 条件；另有 GitHub weekly Trending、Skills weekly Trending、固定 Skill 索引，以及一个 Claude Platform release feed。已知来源的 release/head/readme 指纹用于更新监测。论文、方法、研究和其他原生 signal 的数据格式存在，但不能因此宣称它们都有自动采集器。[E09–E11]

Star 硬过滤仍存在于**保留的 mature lane 搜索**，不再是所有候选的可见性前提；frontier 排序去掉成熟度和 novelty 的分数影响、保留近期样本序，选择混合两条路径；新实体有独立名额。历史 0-Star 正式评审和新实体进入 Stage-B 的证据支持“低 Star 可以被看见”。不能把旧 `stars:>100` 风险当成完全未修复。

仍然存在的偏置：

- 固定关键词和 GitHub 元数据决定主要发现面；新增论文方法、非仓库工具、模型原生工作方式很难自然进入获取链。
- `current_need`、`expected_value`、部分 relevance 是启发式默认，不是用户任务或真实增量测量；AI/Agent/quant 词汇天然有较高先验分数。
- 检索多源最终仍大量折回 repository 身份，社区实际 workflow 可能被压扁成“那个仓库”。
- frontier 无 Star 门槛不等于覆盖新颖性；近期更新、低 Star 也不是 novelty 的证据。
- 轮转、多预算层和限流共享一个公共 API 资源；晚间 Radar 的 8 个限流 query 说明 source 健康直接影响实际可见性。

### 4.2 真实计数，不伪造转化率

只读数据库现有：316 个 repository，1,110 条 candidate observations，涉及 310 个 repository 身份；41 次 scan run；legacy 当前正式判断 28 个 repository，104 条历史判断；Opportunity journal 79 份不可变观察投影为 49 个当前 opportunity。它们**不是同一 cohort 的连续漏斗分母**：含历史导入、手工研究、重复观察、Gap 和不同来源，不可写成 `316→49→14` 的采用率。

41 次 scan 记录：29 `SCAN_SUCCESS`、10 `SCAN_NOT_EVALUATED`、1 `GAP_DISCOVERY_SUCCESS`、1 历史中断状态。今天自然 catch-up 的收集阶段成功过，晚间另一次 Radar 则部分失败。scan 成功不代表整个 review/trial/adoption 周期成功。

建议以后按“某观察窗口内首次出现的独立机会”追踪每一阶段，并记录 budget deferred；被预算挡住不能算噪声或无价值。[R02, R05, R06]

## 5. Review / Trial / Activation 当前漏斗

| 阶段 | 当前可核验事实 | 解释 |
|---|---|---|
| Opportunity 当前观察 | 49：29 TRIAL_RECOMMENDED、9 WATCH、6 REFERENCE_ONLY、5 NO_ACTION | 这是原始 recommendation，不是当前需行动数 |
| 当前行动投影 | 31 RECOMPARE、11 AVAILABLE、3 NO_ACTION、3 WATCH、1 REVIEW_TRIAL_RESULT | 11 份有用试验关联机会不等于全部 14 项能力，旧能力来自其他路径 |
| 关注 | 原记录 attention=true 为 4；当前可见列表另受历史、watch 等过滤 | 不把 attention=false 当无价值 |
| 准备历史 | 32 份非 draft 顶层准备记录：26 NOT_AUTO_PREPARABLE、2 PREPARATION_UNAVAILABLE、3 PREPARED、1 其他 | 版本/来源/profile 重试记录，不是 32 个独立候选失败 |
| 试验 journal | 25 份收据：14 USEFUL_DELTA、6 MARGINAL、3 UNKNOWN、2 NEGATIVE | 含复用和纠正；**不是 25 次独立执行，也不是 2 个当前有效否定** |
| 激活队列 | 16 jobs：13 SUCCEEDED、2 BLOCKED_HUMAN、1 FAILED_TERMINAL | 含底座/旧路径，不能用 job 成功数表示能力数 |
| Stage-B | 80 run：19 SUCCESS、50 SUCCESS_NO_PENDING、7 NOT_EVALUATED、2 PARTIAL_FAILURE、2 INTERRUPTED_RUNTIME_RECOVERED | 部分开发运行也标 trigger_type=scheduler；必须与 OS 链关联才能证明自然运行 |
| packet ledger | 61 COMPLETE | 今晚新 pending 文件可能尚未进入 ledger；COMPLETE 不证明全系统无待办 |

28 份独立完整 autonomous cycle 收据中，14 SUCCESS、8 IDLE、6 PARTIAL_FAILURE；25 份缺少新版 execution origin，3 份明确 DEVELOPMENT。旧证据不能全部追认自然，也不能全部认定手工。

最近三个明确开发周期：12 次 review、2 次实际候选执行、1 项 AVAILABLE；不是三个自然周期。Tidelight 成功；DSH 的 exit-zero `ModuleNotFoundError: yaml` 被纠正为 UNKNOWN；REA 的 TS/import 闭包、Ghidra/TraceDecay 的源码包大小仍是准备限制。旧 DSH NEGATIVE 留在周期历史，canonical correction 另行追加，报表必须尊重 supersession，不能把它同时算一个失败价值判断和一个 UNKNOWN。[E05, E07, E08, R03, R04]

**现有改进值得肯定，但并未证明高吞吐已稳定。** 现在主要阻力逐渐从采用政策转为可重用获取知识、运行环境覆盖、自然执行可靠性和使用接入。

## 6. 主要问题与 16 项偏航逐项裁决

严重度是产品影响排序，不表示本轮应立即修复。P1=妨碍北极星的结构性问题；P2=局部缺陷或明显体验/成本问题。

| 质疑 | 事实裁决 | 当前程度与证据 |
|---|---|---|
| 1 Gap 主导 | **历史存在，当前不再是统一前置门槛** | 非 Gap Opportunity、trial、scoped activation 均已有真实成果。保留 reactive 入口；不再以此作为首要 blocker [E04, E08] |
| 2 整仓库必须优于 baseline | **历史存在，近期已实质修正** | slice 证据、ADDITIVE 功能门槛已贯通；旧 paired-value 文档仍冲突，运行身份仍 repo-shaped [E01, E05, E08] |
| 3 additive/improvement/replacement 混淆 | **部分修复** | ADDITIVE/REPLACEMENT 已明确；IMPROVEMENT 没有独立意图，optional challenger 容易被归 replacement。P1 [E07, E13] |
| 4 UNKNOWN/WATCH 停车场 | **WATCH 无条件永久占位已减轻，推进债务仍在** | 当前真 active WATCH 只有 3；大量 RECOMPARE/NOT_AUTO_PREPARABLE 没有低成本下一动作。P1 [E14, R02] |
| 5 风控成为主要瓶颈 | **不能笼统成立** | 真实权限分层改善；当前 DSH/REA 等主要是依赖、闭包、artifact 约束。独立模型 inspection 曾凭 UNKNOWN license 增加 gate，反映软审查仍会漂移。P1/P2 [E05, E15, R04] |
| 6 未证价值=无价值 | **历史/局部 bug 已被真实案例证实，当前有修正** | LiteParse、VecMem、DSH 保持 UNKNOWN；DSH 曾误判，现 canonical 已纠正。不能持续声称未修 [R03, R04] |
| 7 无当前任务就否定 | **政策已修，机会优先级仍受影响** | reviewer 明确允许无任务低成本 trial；mem0/Ruflo watch 仍等待消费者。应是可选验证策略而非永久价值否定 [E13, R02] |
| 8 准备不了长期挡在外面 | **当前明显成立** | 26 条准备失败记录、DSH/REA/大包限制；重复评审不能修依赖。P1 [E05, R04] |
| 9 Star/榜单主导 | **全局硬门槛已修，入口依赖仍存在** | mature/frontier 混采保留；更多 query 仍不等于技术情报覆盖。P1 [E09–E11] |
| 10 旧项目霸占 slots | **已有实质修复，仍有重新拥堵风险** | 新实体保留名额；整个 profile digest 变更使当前 49/49 comparison_stale，31 RECOMPARE。不能推断已经无限重评，但耦合范围过大。P2 [E03, E09] |
| 11 Discovery 只是 GitHub query 扩张 | **大部分成立，非完全如此** | 另有一个官方 feed、两个社区页面、Skill consumer；缺连续研究/方法/workflow 采集与非 repo 获取。P1 [E10, E11] |
| 12 工程服务于自身 | **明显存在** | 大量迭代用于队列、qualification、投影、benchmark/glue；真实使用集中本项目。必要底座有价值，但之后继续扩内部考试收益下降。P1 [R01, R04, Git 历史] |
| 13 测试负担过重 | **存在低信号与重复保护，不能仅凭 458 判定大量无用** | 7,427 行测试，最新 full suite 约 121 秒；主要成本是跨状态兼容和重建 fixture，不只是执行时间。P2 [第23节] |
| 14 统计不代表能力增长 | **部分成立** | 底座已独立展示，scope 较诚实；尚无完整 native incumbent 画像、任务曝光和长期收益。P1 [E04, E06, R01] |
| 15 17/4/2 是进度幻觉 | **不是假数据，单独作为成功结论会误导** | 14+3、4 历史使用、2 方法有依据；绝对个人 delta、自主率、复用率未知。P1 [第3/20节] |
| 16 低错误率牺牲高能力收益 | **历史强，当前方向改善但尚未完成** | manual batches 实际增加能力；目前又容易优化 exact JSON 小闭包，而排除更高杠杆任务。P1 [E05, R03, R04] |

## 7. 局部 bug、已修回归与 UNKNOWN

### 7.1 本轮可复现的局部缺陷

**中文能力搜索零命中仍返回 MATCH。** `_tokens` 仅提取 `[A-Za-z0-9_]{3,}`。只读查询“产品架构审查 / 只读审查”，得到 Composio、OpenSpec、MetaGPT，全部 `token_overlap=0`，因为 `not query_tokens` 时把所有卡放入排名。英语架构查询本轮也未优先得到已拥有 Archify。它不证明任何中文查询必错，但明确证明“看似 MATCH”可能只是零信息默认排序。[E12]

这是 P2 搜索正确性问题；不需要大型 semantic router。未来应先修无 token 的返回语义、支持中文用途词/显式能力 ID，并对真实库的少量区分性查询验证。**本轮不修。**

**“已排队，待验证”再次混入准备阻塞。** 当前 read model 将 `NOT_AUTO_PREPARABLE`、`PREPARATION_UNAVAILABLE`、`RUNTIME_UNAVAILABLE` 和未归档 `RECOMPARE` 一起投影为 `WAITING_VALIDATION`。实际页面显示14项等待验证，而activation queue的16项均为SUCCEEDED、BLOCKED_HUMAN或FAILED_TERMINAL，没有待执行/运行中job。Opportunity仍可能被后台重新准备，因此不等于没有后续机制；但“已有执行条件的队列”这个标签没有成立。应展示具体等待准备/复评条件，而非暗示执行计划已存在。这是已改善过的pending语义在新路径中再次泄漏的P2投影问题。[E18，dashboard_read_model.py:368]

### 7.2 真实发生过、已修复的 bug

- DSH 将 SDK/import error 序列化为普通 JSON 且 exit 0，旧 evaluator 当功能负例。已修为 INCOMPLETE/UNKNOWN，并追加 correction。它说明 exit 0、schema 合法、甚至“独立模型通过”都不足以证明核心路径完成。
- 准备 inventory 曾忽略大入口文件；selector 缺 size 信息。已修，不能继续列为当前 bug。
- 最新 health 对 nullable activation 的投影已修。不能为本报告再加一遍 regression。
- Windows 编码、structured-output 降级、限额截断等 TradingAgents 胶水问题属于历史案例；完整工具结论已结束，不应重新开发。[R04, E08]

### 7.3 不能假装确定的事项

Chancellor 控制中断来源、长期 container 可用性、未记录原生工具覆盖、全部领域的新颖性、用户节省时间、方法普适性均 UNKNOWN。Radar 今晚限流是确证；“因此必须新建调度器/服务/购买 API”不是事实结论。

## 8. 架构问题：四个主要错位

**A. 能力模型与运行身份错位。** schema 多对多，激活/回滚/计划仍 repo-keyed。一个项目的多个独立能力、同能力并存 challenger、单 slice 停用都难以自然表达。只修 UI 标签不能解决。[E01, E02]

**B. 当前状态有多套权威。** 一份有用收据、一个个人状态、一个 active pointer、一个 job、flow note 和旧 activation 可能各说一部分。read model 需要不断组合与排除，历史 correction 又不天然传播到所有 cycle aggregate。保留不可变证据是对的；让不可变观察承担可变决策索引、又与 SQL 并列权威是债务。[E03, E04, E14]

**C. 获取知识与产品获取器脱节。** 多个手工批次的依赖固定、模型/二进制组装、compatibility 修正保留在 ignored state helper；生产准备器主要支持小型 Python stdlib/Node 闭包。成功经验没有自动成为可重用交付描述，下一次仍需 Codex 重新组装。[E05, R04, R07]

**D. 使用与续新是外围协议。** router 依赖显式 task JSON、desired_output 和预暂存文件；Archify、Radar 各走专用入口；方法靠固定映射。真实使用记录要求另写 consumption JSON，且原样输出包含在交付文本中。这有助防刷 USED，但不能一般表达“图计算指导了决策”“图像进入 PPT”“视频被剪辑”“摘要改变了下一动作”。续新主要 advisory，缺 per-consumer incumbent/default 的替换与回滚闭环。[E06, E16]

## 9. 产品方向错误：应纠正什么，不应推翻什么

真正应放弃的方向：

1. 把外部世界切成待审批 repository，最后才问用户能做什么。
2. 把所有获取都当作替换竞赛，让低风险新增工具证明全面胜过模型。
3. 把“能被现有 evaluator 精确检验的最小函数”当作值得增长的全部能力空间。
4. 把证据数量、AVAILABLE 数量和系统自用的 USED，当成用户收益的充分代理。
5. 把每次失败都升级为新的协议、框架或考试，而不先问该方向是否值得继续。

不应推翻：主动发现、低 Star 可见性、fixed artifact、真实权限边界、可逆执行、slice 采用、方法独立吸收、UNKNOWN 与负值区分、试验不计 USED。它们服务正确目标；应让它们更便宜、更一致，而不是取消。

**应改变的是优化对象：从“把候选解释清楚并审得严”转成“以可承受的注意力、运行和维护成本，增加或升级可消费的用户结果”。** 允许零采用的平静周期；不能把连续零能力收益自动解释成系统很克制。

## 10. 应保留的模块与资产

| 保留 | 原因 | 边界 |
|---|---|---|
| Python 本地单体、SQLite、loopback UI | 适合个人系统，部署与排障成本低 | 整理内部职责，不先换技术栈 |
| 固定来源/制品、哈希、append-only 收据 | 可重现、可纠正、可追责 | 哈希不是价值、安全或使用证明 |
| 现有 executor、公共 egress relay、资源/清理边界、common runtime | 已实际验证，重造代价高 | 按真实权限复用，不因工具名字升风险 |
| Stage-B packet、工具禁用的 bounded review | 外部文本与执行权限分离 | 审查判断可错，不能充当唯一 oracle |
| 幂等 claim、retry/backoff、crash recovery | 自主系统必需 | 合并重复状态权威，不删除真实失败 |
| mature/frontier、新实体保留名额 | 防止热门与已知仓库垄断 | 作为 sampling policy，不固化永久分类配额 |
| scoped AVAILABLE、方法证据、真实消费区分 | 已跨过“全采用/全丢弃”二元选择 | 不把 AVAILABLE 等同默认/最佳/USED |
| 已采用能力与两项方法 | 有实际功能或使用证据 | 迁移时保持原资格和范围，不要求重考全部 |
| Windows 现有任务与自然证据校验 | 系统已有运行入口 | 下一步维修另立目标，本轮不触碰 |

## 11. 应重构的模块

按产品收益排序，而非按文件大小排序：

1. **Capability Portfolio + Invocation binding**：从 repo active pointer 转为 implementation delivery；纳入已有原生、技能、服务、方法的明确覆盖，消除“库里没有=用户不会”。
2. **Acquisition description**：把已成功的固定制品、依赖清单、入口、适配补丁、资源边界和 smoke/acceptance 固化成可重用的能力交付包；不是通用 package manager。
3. **Opportunity projection / evidence authority**：当前工作索引与不可变观察分工；只按相关能力/合同变化失效，不用整画像 digest 触发全量重评。
4. **Task consumption**：一个宿主可调用的 discover-owned → invoke → receipt 接口；由受控消费者自动关联消费，人工补充价值判断。不要要求用户记枚举、手工复制 JSON。
5. **Renewal**：明确每个任务上下文的 incumbent 和 optional challenger，升级、默认切换、回滚、停用由现有 job 执行。
6. **Read models / UI**：合并 `capability_library`、`human_library`、`human_toolbox`、dashboard 各自的当前状态判定，输出同一份 portfolio projection。
7. **配置与文档**：减少双份 defaults 漂移，将 dated report 与现行产品契约分离；`CURRENT_PROJECT_STATE` 不再是 9 月 2 日的静态权威。[E18, E19]

## 12. 应删除或退出主路径的东西

本节是未来迁移建议，本轮不删除任何代码或历史。

| 删除/退出项 | 具体理由 | 保留什么 |
|---|---|---|
| 全局 Gap-confirmed 前置要求 | 未知新能力不应等待用户先失败 | Gap 作为 task need 的一种来源，旧 Gap 证据保留 |
| 所有 acquisition 必须 paired baseline win 的旧通用表述 | ADDITIVE 不适用；与现行代码冲突 | improvement/replacement 的公平比较 |
| 仓库级 AVAILABLE/USED 作为运行真相 | 会污染 slice 或约束多实现 | repository 作为来源与维护对象 |
| “已批准待验证”却无 job/条件/所需行动的状态 | 空状态制造假进度 | 有排期工作、有明确 gate、或机会历史 |
| 无 condition 的 WATCH、到期静默续命 | 没有可观察计划 | searchable history；有事件/期限的 watch |
| 将 NOT_AUTO_PREPARABLE 当永久终点 | 描述适配器能力，不描述候选价值 | 具体 blocker、owner、可解除条件和准备预算 |
| 为失败 retrieval/controller benchmark 继续维护通用产品入口 | 当前没有采用结果支撑其成为核心平台 | 冻结研究与重放材料，真正有用的独立预算边界 |
| TradingAgents 专用 provider/budget/benchmark 作为主产品依赖 | 完整工具已 NOT_ADOPTED，无理由继续其主线 | 隔离为历史实验工具；secret/cost regression 与有效方法证据 |
| 重复人类标签映射和静态源码字符串测试 | 同一真相多处维护、重构成本高 | 少量 public contract 与真实页面行为保护 |

不能把“删除模块”误解为删历史、清空队列或清除负面证据。先迁移读写权威、证明历史可读，再移除旧生产路径与仅保护它的测试。

## 13. 新的核心概念模型

| 概念 | 推荐定义 | 当前缺口/迁移方向 |
|---|---|---|
| Project | 外部项目/产品/研究工程的来源身份；GitHub repository 是其中一种位置 | 不再作为激活、采用、使用的主实体 |
| Capability | 用户可完成的结果/操作，以及适用任务、输入输出、限制 | 用可独立调用且有意义的结果划分；不按 repo、函数、技能数膨胀 |
| Method | 可复用的决策/工作实践，机制、适用情境、停止条件和使用证据 | 可独立于工具采用；有机制和一次有效低风险使用即可轻量保留 |
| Implementation | 提供 capability 的具体路线：原生模型、工具、skill、MCP、工作流等 | 版本、adapter、依赖与环境由 delivery 绑定；允许多实现并存 |
| Evidence | 有来源、范围、时间、原始结果和因果边界的不可变观察 | 区分 claim / functional / comparison / use / failure；纠正显式 supersedes |
| Usage | 某真实任务调用了某 delivery/method，并被后续步骤消费的观察 | usage 与 useful 分开：负面真实使用也必须可记录 |
| Opportunity | 外部变化可能带来某项用户结果增量的假设与可执行下一动作 | 可以来自研究/方法/反馈；无需 repo、Gap 或安装 |
| Incumbent | 某任务上下文当前选用的实现或人工/原生路线 | 是有上下文的角色，不是全局永远最佳的实现 |
| Challenger | 对该上下文提出改善/替换证据的另一实现 | 可选比较对象，不因同功能就自动拒绝 |
| Renewal | 由上游变化、使用、失败、成本或新 challenger 触发的组合维护决策 | 不只是重新评审 source；最终能并存、升级、切换、回滚或退休 |

补充一个实现层概念 **Delivery**：某 Implementation 的固定版本 + 已验证 scope + 入口 + dependency/artifact closure + execution envelope。它是可调用部署单元，不是新的业务 ontology，也不要求立即建一堆表。现有 activation job/contract 已有大部分数据，缺正确的身份归属。

```mermaid
erDiagram
    PROJECT ||--o{ IMPLEMENTATION : provides
    IMPLEMENTATION }o--o{ CAPABILITY : realizes
    IMPLEMENTATION ||--o{ DELIVERY : versions
    PROJECT }o--o{ METHOD : informs
    EVIDENCE }o--o{ CAPABILITY : supports
    EVIDENCE }o--o{ METHOD : supports
    OPPORTUNITY }o--o{ CAPABILITY : proposes
    TASK ||--o{ USAGE : consumes
    DELIVERY ||--o{ USAGE : executes
    METHOD ||--o{ USAGE : guides
```

Incumbent/challenger 是带 `task_context + capability + delivery` 的比较关系；Renewal 是决策/工作记录。不要为每个名词建一个独立微服务或状态机。论文、官方公告、社区实践等 Evidence source 不必伪装成 Project/repository。

## 14. 新的生命周期：业务事实、工作状态、权限分开

保留用户可理解的主线：

`Signal → Opportunity → Understand/Acquire → Trial → scoped AVAILABLE → Real Use → Renew/Retire`

它是解释路径，不是所有对象共享的单一长枚举。推荐三条正交轴：

1. **Portfolio**：候选、可用、暂停、退休；方法另有参考/采用。USED 是使用事实派生的徽标和最近日期，不再做只能前进的“毕业状态”。
2. **Work item**：待处理、运行中、等明确条件、完成；失败带类型和可重试时间，不衍生十几个候选价值状态。
3. **Evidence / authority**：功能完整程度、比较结果、真实消费；以及当前任务被授权的数据/权限/费用。有效证据不自动授予权限。

UNKNOWN 是证据结论，不能同时承担排队状态和永久分类；WATCH 是有触发器/期限的待条件工作；NOT_ADOPTED 必须绑定 scope、版本和原因。一个 source 的工具被否定，不妨碍采用其独立方法或另一功能，但也不能因“还有 untested paths”无限重开测过的负例。

低频有用能力无需因暂未使用被取消 AVAILABLE。未测试的“可能功能”留 Opportunity，不进入 portfolio 的可用层。

## 15. 新 Discovery：技术变化到能力假设的情报层

### 15.1 统一信号协议，保留不同证据类型

轻量 source adapter 输出：来源身份、原始定位/版本/时间、变化内容、原文证据、使能能力假设、已知关联。source family 可以是项目/制品、研究、社区实践、模型平台、真实使用反馈。它们共享去重/预算/trace，不共用“GitHub 热度=价值”的解释。

初始组合保留现有 mature/frontier、release、Skill 索引、官方 feed；下一步只为**真实漏检**补最有价值的研究/工作实践入口。不要现在机械实现 arXiv、MCP、PPT、视频等每一个关键词的专门 crawler。

### 15.2 从文章或仓库里抽出“能多做什么”

机会首先回答：使什么任务成为可能？现有路线是什么/未知？是新能力、改进还是替换？关键证据是原作者 claim、社区采用、独立结果还是本地实际使用？下一步最小信息增益是什么？

方法/社区工作方式可以直接进入便宜的理解和单次任务应用，不必经过代码安装；研究主张可以进入知识/方法机会，不能为了采用数字变成可执行工具。

### 15.3 Sampling

成熟、frontier、个人相关性、挑战 incumbent 和少量未知领域探索共同竞争预算；按当前池动态分配。保留新实体的机会，给未解析/延后保留水位，不因断网清掉。低 Star 不降可见性，高 Star 不赋予新颖性。别用固定行业配额伪造全面性。

利用更便宜的变更摘要/去重确定是否值得深评，而不是每条信号都完整比较全能力档案。已知 repo 的无实质更新应安静；一个新独特能力的低热度来源应有明确进入 review 的路径。

### 15.4 可感知的用户输出

用户应能读到：“最近三件可能改变你工作方式的变化；系统已经替你小试了什么；已有方法有何变化；哪些没有行动以及原因”。不能只输出 40 个 repo、低层状态或“本周热门”。长期没有有意义新情报，必须区分外部平静、source 失效、采样盲区和用户相关性判断偏差。

## 16. 能力增长机制：ADDITIVE / IMPROVEMENT / REPLACEMENT

| 意图 | 关键问题 | 够用的低风险验证 | 进入 portfolio | 继续/停止 |
|---|---|---|---|---|
| **ADDITIVE** | 新的用户结果，或新增可调用/可复现路线是什么？ | 原上游核心路径真正完成；有代表性输入、可核验输出、独特用途和可接受成本；没有现成路线时无需 baseline 胜利 | 可选 scoped AVAILABLE；明确未知与限制 | 没有当前任务不判无价值；只是 echo/import/schema 成功不采用 |
| **IMPROVEMENT** | 相同任务是否更好，改善哪一维？ | 公平 incumbent 对照；一次代表性低成本任务可支持 limited optional use；不能故意削弱原生基线 | 可选并存或特定情境推荐；不迁移默认 | 收益抵不偿成本则不采用；环境失败保持 UNKNOWN |
| **REPLACEMENT** | 是否值得切换默认并承担迁移/回归风险？ | 覆盖 incumbent 的关键真实任务、迁移数据/输出兼容、已知回滚；严格度随影响而增加 | per-consumer default 切换；旧版保留 rollback 窗口 | 先切一类任务；证据不足继续并存，不能直接 retire |

ADDITIVE 的“ABSENT”必须说明参照系：仅 PTI 记录缺失、用户完整路线缺失，还是已有功能缺少稳定本地入口。未知原生覆盖应标 UNKNOWN，而不是宣称用户以前做不到。这个校准不应重新变成低风险试验的重型门槛。

对没有低成本 exact oracle 的能力，不必改造成玩具 JSON 来适应 executor。可用领域最便宜且可信的验收：文档/PPT 实际渲染与引用；音频抽样听读；视频抽帧/时长/轨道；研究证据与遗漏复核。核心是证明该 scope 产生有用结果，不是统一打分框架。

一个经过审阅的 fixture 可以支持功能与限定 AVAILABLE，但不能支持 USED；代表性真实任务可以同时产生功能、比较与消费证据。输入构建、阅读、纠错和维护成本要计入，而不是只报告容器运行秒数。

整工具没有净价值时，依现有机制选择：整体采用、独立 capability slice、method harvest、NO_ACTION。method harvest 只在有明显可移植机制时做，不能每个 rejected tool 都追加提炼工程。

## 17. Renewal：维护当前可用组合

当前值得保留的：source freshness、增量 review、incumbent/challenger 描述、FAST/STABLE cadence、MODEL_NATIVE_SUBSUMPTION 线索、升级/退休不自动等价新版本。[E16]

推荐闭环：

1. 每个 delivery 记录固定版本、最近可用性/使用结果、维护信号和兼容限制；不是每次读取 UI 都探活所有容器。
2. release/deprecation/兼容变化、实际失败、成本恶化、用户反馈、新模型原生能力、具体 challenger 触发一次有范围的 renewal。
3. 先判断变更是否影响**正在使用的 scope**，再决定无需行动、小 smoke、代表任务比较或迁移；无需每次完整资格重考。
4. improvement 支持并存/情境选择；replacement 才改变消费者默认；稳定升级可在已授权的同权限边界自动进行，影响扩大则需 gate。
5. 切换保留旧 delivery、源身份、结果与回滚窗口；历史 usage 始终指向当时 delivery。
6. retire 撤销未来选择，不抹掉过去已用事实。低频但独特工具因没新任务而不应自动退休；长期不可运行/被更好路线取代才有实质依据。

当前还没有足够证据证明自动升级/替换/退休闭环完成，因此不应在 V1 首页宣称“自动维持最佳组合”。目标可以是**当前最佳已知且可用的组合**；“全球最佳”无法证明，也不值得为之反复 benchmark。

## 18. 风险分层：保留真实边界，退休双重 tier 语义

当前 numeric `risk_tier` 与历史 `activation_tier` 含义不同：T1 在一处是 bounded executable，另一处是 declarative skill；T2 在一处是联网，另一处是普通本地工具。代码有意保留兼容，但产品、诊断和维护成本高。[E15]

**推荐继续保留 0–4 级摘要，不发明第六级；权威改为实际 execution envelope。**

| 展示级别 | 实际行为边界 | 自动推进原则 |
|---|---|---|
| T0 信息/方法 | 只读来源或在普通回答中使用方法，无第三方执行 | 自动获取/理解；提示词不能获得权限 |
| T1 受限本地 | 固定制品，公开/合成选定输入，隔离、短时、可逆、无凭据/主机写入 | 自动准备、试验及有价值时 scoped AVAILABLE |
| T2 受限公共网络 | T1 边界加明确公共网络目的、流量与目标范围 | 控制已落实才自动；不能把 public-egress 当任意账户授权 |
| T3 账户/付费/持久集成 | credential、付费 API、账户连接或超出单次的服务生命周期 | 初始明确授权与限额；权限不扩张时复用有效授权，避免反复询问 |
| T4 高影响数据/主机动作 | 敏感/受保护数据、admin、广泛写入、真实金融账户、破坏性副作用 | 任务限定人工 gate；不能被低层 trial 降级 |

这些级别是摘要，数据敏感性、写入范围、网络目的、费用、持久性、凭据和撤销各自检查。选定私有文件的纯本地处理、一个公开页面 GET、控制浏览器登录账户、admin 变更不能因“都需要文件/浏览器”归同一权限。

当前轮没有新增任何 private/credential/persistence 授权。`D:\money` 保持独立硬边界；任何试验不能触及它。容器可能有残余风险，不作绝对安全承诺；也不因“第三方代码”身份就让每个 T1 都等待用户审批。

## 19. 自动化与人工边界

| 动作 | 可自动的条件 | 需要人的实际情况 |
|---|---|---|
| 发现/阅读公开信号 | 已有合法公共 source、bounded fetch、无执行 | 新账户、受限内容、未知敏感输入 |
| 获取制品/普通 runtime | 固定可信定位与完整性，预算合理，现有受限准备环境 | 权限扩张、系统级安装、特殊用途限制或高成本 |
| 试用 | 真实 T1/T2、明确 scope、可逆输入输出、已封闭依赖、验收可行 | credential、付费、敏感数据、主机控制、破坏性/常驻特权 |
| scoped AVAILABLE | 功能/价值证据符合意图，入口可调用，限制清楚 | 自动采用将改变现有高影响默认或权限 |
| 实际使用 | 宿主已有真实任务授权、task fit、消费边界内 | 使用新账户、读新保护域、对外发布/交易等后果 |
| 方法采用 | 机制可信、低风险、真实一次工作有效且可撤销 | 方法隐含高影响现实动作不能借采用豁免 |
| 更新/替换/退休 | 同权限稳定升级、明确回滚与代表任务证据，可逐步开放 | 数据迁移/删除、高影响默认、扩大权限或费用 |

不确定但有高潜力：保留机会与具体试验方向；不污染正式能力。没有低成本可行验证：等待明确 artifact/runtime 条件，或以一次性工作项寻求准备支持；不能循环完整 review。当准备成本高于潜在收益，应按获取经济性停止，不假装候选无价值。

自动化预算限制时间、CPU、内存、disk、network 与注意力；付费 API 长期自动授权仍未开放。模型生成 adapter 的权威来自受限 executor 与经验证的 delivery，不来自模型说“approved”。

## 20. Metrics：围绕获得、消费与改善

**北极星指标建议：在观察窗口内，经真实工作确认的新增/升级用户结果，以及为此付出的人工介入与总成本。** 暂无真实任务的潜在能力与真实收益分栏，不因没有任务就删除前者。

| 指标 | 定义/用途 | 防作弊与当前基线 |
|---|---|---|
| 新增可调用 scope | 有独立用途、核心路径与可用交付，不按 repo/skill 数计 | 当前14用户能力；绝对新增性需补 incumbent 认知 |
| 新能力 / 改进 / 替换 | 按三种意图分别统计 | 不把 optional addition 算 replacement 成功 |
| Eligible→试验→可用用时 | 固定 cohort；单列 source、准备、gate、运行等待 | 失败/延后不消失；本轮无可比全量历史基线 |
| 自动获取比例 | OS/宿主真实来源可证明、无需开发者推进的可用增量 / 同 cohort 全增量 | 新V1自然增长尚未证明；旧origin不明不补填 |
| 真实采用/使用转化 | 首次出现→可用；首次出现→真实消费；可用→合适任务出现后消费 | 不拿316 repo或4/14当转化率 |
| 实际复用与可靠性 | 按有匹配任务的次数算选择、成功、失败；近期/历史分开 | trial/smoke不计；4是历史USED能力数 |
| 人工介入/注意力 | 几次需要人提供权限、修复、挑选、解释；可跳过的提示占比 | 用户没点不等于节省；本轮UNKNOWN |
| 时间/步骤/重复劳动 | 同任务原路线与新路线有记录的差异，含输入准备、阅读、纠错 | 没有对照不编“省50%” |
| 研究/AI workflow质量 | 可追溯性、事实错误、遗漏、完整性、人工核查与token成本 | 与主观满意度并列，避免指标越多越好 |
| Coverage | 用户任务空间已知路线、明确空白和未知；包括 native/skills | 无任务时保留选项价值，不做领域凑配额 |
| Renewal效果 | 实际升级、默认切换、回滚、退休及其任务收益 | 发现release不算升级；退休数量不设目标 |
| 噪声/失误成本 | 每个有效机会消耗的评审、运行、用户注意力；错误采用/误拒的纠正 | UNKNOWN与deferred不算噪声或否定 |
| 生命周期 | 未解除blocker、watch到期、stale与旧版本积压 | 变绿/清历史不算改善 |

每个指标有可读分母、时间窗口和来源。不要再发明综合“能力成长分数”；允许“健康运行，没有值得行动的新变化”，但 source 故障必须与外界平静分开。

## 21. Control Center：从资产展柜走向任务与变化

### 21.1 实际界面观察

本轮用现有 DashboardServer 临时提供只读页面，仅 GET，随后关闭；没有初始化 DB、提交反馈或执行任务。检查了1440×1000首页、能力库、短音频能力详情及390×844窄屏。

现有优点：中文主导航明确；用户能力/运行底座/方法已经分开；能力详情展示已验证/未验证 scope；窄屏抽查未见水平溢出，导航与内容可读。不能说当前UI完全没有产品设计。

主要问题：

- 首页大幅背景与单一项目 hero 占据首屏，实际显示 Gravitas 与泛化“Radar 最新捕捉到”文案；没有直接告诉用户今天能多完成什么。
- 14用户能力、3底座、2方法、14等待验证、55已评审项目仍是主要数字；等待验证不能一眼区别准备阻塞、可执行队列和人为等待。
- “值得尝试的新机会”同时放已采用的 LogicSolver/NetworkX，机会与已获得能力混杂；文案含英文执行字段及较长review段落，增加阅读负担。
- 新能力详情能看到 Scrybe ≤25秒/tiny等限制，但“现在可以使用”没有直接的任务输入/发起入口；需转仓库页或由Codex理解合同继续操作。
- 库首页保留“已评审项目总数”，而“已替我完成的真实任务、适用工作、最近使用收益”不是主要信息。

这是信息架构问题大于简单美化问题。视觉品牌可以保留，首屏空间应让给结果、变化和当前任务。未做全站可访问性认证、所有设备/主题组合或性能测试；不能声称无视觉缺陷。[E18, R08]

### 21.2 推荐界面

首页按顺序回答：

1. **我现在要做什么**：输入真实任务、选定文件/数据范围；先找现有能力，合适才调用。
2. **最近获得/升级了什么**：以结果描述能力，列限制、来源、上次验证、开始使用。
3. **系统替我做了什么**：真实试验、真实使用、节省/失败与下一动作；不要默认展示所有内部事件。
4. **值得关注的技术变化**：少量高信息增量，含方法/研究/平台变化，不只repo。
5. **需要我做什么**：只有具体权限、费用或选择；能后台处理的queue不转给人。
6. **运行与观察**：当前故障/恢复时间可见，详细OS链、phase、合同与历史在诊断页。

能力页按用途与适用任务组织，并存实现和方法在里面；WATCH/待条件与纯历史分区。用户可以问“这段音频能整理成会议提纲吗”，系统回答当前转写scope是否适合，而不是先要求用户知道 Scrybe 或 PUBLIC_JSON_FILE。

## 22. PPT、视频、多媒体与其他未来能力域

它们属于用户能力空间，不能因为不适合纯文本 exact JSON 就被架构排除；也不能为每一类建一套发现/采用/数据库。

| 类型 | 一致的能力合同 | 最小有效证据 | 特殊边界 |
|---|---|---|---|
| PPT/文档/PDF | 选定素材/事实/模板→可编辑交付+预览 | 实际渲染、事实/引用、版面与可编辑性 | 缺失事实不造；外发另外授权 |
| 视频/音频/图像 | 选定媒体→字幕/剪辑/图像/成品及参数 | 抽帧/试听、时长/轨道、内容质量和实际消费 | 较大制品/运行预算；非默认全盘扫描 |
| 浏览器/屏幕/软件操作 | 当前授权任务与目标→可观察动作结果 | 实际前后状态、选择/执行范围 | 凭据、账户、付款、发布、删除按真实动作gate |
| 研究/写作/翻译 | 来源与任务要求→可追溯交付 | 引用、事实/推断区分、可读性、代表任务结果 | 质量评估不能只用schema或长度 |
| 数据/科学/finance research | 明确数据与操作→结果/图表/模型 | 数值/残差/范围或公共历史任务对照 | 研究不等于账户交易；禁止越过保护域 |
| AI model/context/memory | 指定工作流→上下文/记忆/模型路线 | 隐私、调用成本、可恢复性、任务质量 | native也要识别；不把更多agent视为更好 |
| UI/UX与可视化 | 用户任务/信息架构→界面/图表 | 实际页面、操作完成与可读性 | 产品体验与后端正确性并重 |

复用现有宿主已具备的文档、PPT、PDF、媒体、浏览器能力作为 incumbent；**先登记其可用性与任务范围，不能仅凭本对话技能列表断言它们全部已运行成功**。未来只有真实任务/高潜力机会要求新输入输出类型时才扩 delivery contract。二进制、目录制品、结构化数据、文本、动作回执应是少量媒体/效果类型，不是每工具一个framework。

## 23. Test Diet：完整清点，按失效风险决定保留

### 23.1 基线与判断

静态清点：66个生产Python文件 / 14,388行；51个test文件 / 7,427行；AST识别458个test方法，与最近完整运行458一致。该数量不包含用户收益，也不能直接说明过测比例。

最新完整日志：`state/autonomous-growth-20261016/full-suite.final.err`，**458 PASS / 121.443秒**；其后最后nullable-health小改动有focused检查与实际read projection，未再运行full suite。日志本身含测试故意触发的CLI错误输出，末尾OK不是生产dashboard报错。本轮报告未改代码，**没有为报告重复跑suite**。

逐文件清单见附录A。通过所有方法名/结构、断言形态清点，并对核心边界、复杂fixture、搜索质量、UI源码字符串、schema字段、legacy/recovery重叠等作正文核对。不是逐条断言的动态有效性证明，也没有做mutation testing。因此不声称“已证实X%无价值”。

### 23.2 应保护的真实契约

- public/synthetic无凭据trial与真实credential/host/admin/protected-root不能混淆；费用硬上限/secret边界保留。
- 真实上游核心路径完整后才判断价值；SDK、runtime、准备、provider失败分别记录；exit0不等于完成。
- fixed source、依赖完整性、输入时间边界、rollback与cleanup；archive逃逸、大小和挂载等真实边界。
- job/claim幂等、进程中断恢复、projection重试不重复调用/激活；自然OS成功不被手工CLI冒充。
- scoped AVAILABLE不污染同repo其他能力；usage必须真实消费；方法机制和采用证据正确。
- 历史不可损坏，纠正可追踪、重放不加次数，旧库一次迁移不丢数据。

### 23.3 具体删并/重写候选

| 测试位置 | 问题 | 建议 |
|---|---|---|
| `test_capability_search_quality.py:30` | fixture多个候选塞入几乎相同大量关键词，只验≤3/MATCH或NO_MATCH；不足以证明相关性 | 删除弱“quality”断言，保留public limit；用少量真实用途区分、中文zero-token与native/no-match行为替代 |
| 同文件`:38` | 同次快照调用函数两次相等，只验证纯函数确定性，收益低 | 合并到一次稳定排序/幂等contract，不独立维护 |
| `test_review_queue.py:17` | 仅断言REQUIRED_FIELDS包含两个字段 | 与schema/public packet contract验证合并，删独立schema trivia |
| `test_dashboard_assets.py:12/:17` | 9个源码字符串包含/不包含断言，耦合具体实现；有历史点击bug背景，不能丢行为保护 | 以一个实际hash导航/卡片点击journey覆盖，删除具体JS拼写锁定 |
| `test_windows_shortcut.py:36` | 只要求脚本全文ASCII，重构/正常本地化易误伤 | 保留真实PowerShell5.1解析/编码回归或一个发布检查，删泛化全文限制 |
| `test_core_genericization.py:146` | 两份defaults严格同步测试在保护重复配置 | 先单一打包来源，再删双份一致性维护测试；不能在两份仍存在时盲删 |
| activation/runtime/risk/trial/worker各组 | 多处重建整库和类似credential/service/host拒绝案例 | policy层覆盖参数规则；保留少量端到端证明所有入口都受同一policy约束，合并相同状态排列 |
| gap42项与qualification13项 | 许多在保护旧Gap/qualification层的细分状态与重复schema | 随Gap退为一种need、旧qualification退出主路径，把不再存在的状态测试一起删；数据迁移与保护边界保留 |
| `test_bounded_retrieval.py`10项 | 保护未采用研究controller，不能证明主产品价值 | 与冻结研究工具归档到独立回放组；若生产无引用再退出默认suite，不能盲删仍使用的wire/预算保护 |
| human_library/toolbox/dashboard projections | 同一采用/使用事实经过多套label验证 | 合并到统一portfolio projection契约；UI只测试该契约消费与关键journey |

这不是“删50%”计划。字面membership断言并非一概低价值：path拒绝、secret不出现、schema边界可能恰是正确保护。mock也并非原罪；不能用大量mock替代真实OS、artifact与首次集成证据。

### 23.4 验证分层

开发默认只运行相关规则/回归；重要集成点完整suite一次；真实runtime/source适配器在变更边界跑一项受限integration；nightly/pre-release覆盖全量与兼容迁移。静态报告不新增产品测试。跨领域能力用少量高信号acceptance artifact，避免每个repo重复一套排列组合。

优先减少**被测试的错误抽象和重复权威**，再瘦测试。DSH是在此前458通过后由真实trial揭露的，说明需要更好的“核心路径是否完成”契约，而非再增加几十个相近schema分支。[E20, R04]

## 24. 技术架构：一个推荐，不再堆一个平台

比较三条路线：

| 路线 | 优点 | 主要代价 | 决定 |
|---|---|---|---|
| 原repo流水线继续补glue | 短期变更少 | 身份、状态、手工准备与使用摩擦继续累积 | 不推荐作为主线 |
| 多Agent能力操作系统/新服务平台 | 理论扩展强 | 新scheduler、存储、协议、协调、治理吞噬产品收益 | 不推荐 |
| **能力中心的本地模块化单体** | 沿用执行/存储资产，重划权威和交付，能连接真实任务 | 需要有边界的数据/身份迁移与消费者接入 | **推荐** |

推荐内部模块：

```mermaid
flowchart LR
    W[外部技术变化 / 用户真实任务 / 使用反馈] --> I[1 Intelligence\n来源与能力机会]
    I --> P[2 Portfolio\n能力/方法/原生覆盖/当前路线]
    P --> A[3 Acquisition\n意图/制品闭包/代表验证]
    A --> E[4 Execution adapter\n现有隔离/runtime/权限]
    E --> P
    T[真实任务宿主\nCodex或其他消费者] --> C[5 Consumption\n匹配/调用/消费回执]
    P --> C
    C --> T
    C --> R[6 Renewal\n健康/挑战者/升级/退休]
    R --> A
    R --> P
    P --> UI[Control Center\n任务/新增结果/待我决定/运行健康]
    I --> UI
```

SQLite存当前工作索引与portfolio选择；不可变artifact存原始证据和较大输出；一个现有后台worker消费有界工作项；同一应用层向CLI、宿主入口和UI提供服务。不要求立即改成六个目录；先移动权威边界和调用关系。

模型负责理解、提出假设/adapter/评价建议，代码负责身份、权限、预算、执行和历史一致性；真实功能/消费证据负责限定成功。独立模型复核能降低部分错误，不能把同一模型体系的两个答案叫统计独立证明。

网络、凭据与具体工具依赖留在adapter；核心portfolio不import TradingAgents/provider/某repo特例。调用方能声明任务、输入范围与需求，系统返回route/可调用binding/结果receipt，而不是要求调用方复制内部DB状态。

## 25. 数据模型建议：集中当前权威，证据仍不可变

**不保留“数据库绝不能变”作为原则，也不因重置先全库重建。** 推荐沿用SQLite并设计一个可回滚的v1 schema迁移。

| 现有 | 目标职责 | 最小迁移 |
|---|---|---|
| `capability_sources` / repositories | 来源身份、repo元数据、维护指纹 | repository变来源子类型；保留稳定GitHub ID、rename历史 |
| `capabilities` / methods | 用户结果/方法机制、适用任务、限制 | 增加少量契约字段；native/skill/service可以是已有implementation类型 |
| `implementation_capabilities` | 多对多scope关联 | 保留，避免一个任意大写新ID就必然算新增能力 |
| `activation_records` / active.json | delivery readiness与当前可调用绑定 | **从repo主键迁为delivery/implementation身份**；同repo多slice、同cap多实现可并存 |
| `personal_states` | 当前portfolio projection | 不再同时维护repo-state和cap-state真相；USED由usage事实派生 |
| Opportunity/trial JSON | 原始观察/功能/比较证据 | 保留不可变文件；SQL只存索引、范围、supersedes和工作链接 |
| stage_b/activation/delta queues | 不同工作kind的执行状态 | 分阶段共用work item语义与claim/retry；不要求先合成通用workflow engine |
| invocation/real_use/method_evidence | 执行、消费、价值与方法使用 | 执行成功、消费成立、价值好坏分列；同任务可关联多个结果与方法 |
| source freshness / renewal advice | 来源健康+消费者当前路线+renewal工作 | per-context preferred binding；默认切换和retirement另留决策证据 |
| flow notes / UI特例 | 历史兼容与人工补充 | 可读导入为watch条件/历史注释；不继续承担核心运行权威 |

新记录的关键键：`capability_id`、`implementation_id`、`delivery_id`、`task_id`、`evidence_id`、`work_id`；source revision与artifact digest独立。**不是所有对象都要hash成用户不可理解的主名。** 哈希只做完整性/幂等，UI展示实际用途与时间。

依赖失效只绑定相关输入：源版本、scope、执行合同、当前参照路线、policy版本。全profile任何无关新增不应让所有旧机会都“过期需重比”。证据不可变不妨碍当前决策被更新；更新必须保留旧依据而非重写事实。

## 26. 迁移方案：分段替换，避免双写永久化

### M0：冻结与校准

接受本报告后再实施。固定现有代码/DB/schema/artifact清单与备份，记录14+3、4、2及每项scope。新建一份短的现行产品契约，旧报告保留为历史；不要再以stale CURRENT_PROJECT_STATE作事实。

### M1：portfolio身份与原生参照

为现有14项用户能力和两方法映射delivery；保留资格，无需全部重跑。对现成原生工具/skill/常用路线作最小显式登记，未知保持未知，不扫描未授权项目。将底座迁为runtime projection。

提供只读新projection，与旧profile按每项scope/状态/证据对账。此时只有一个旧写入权威；新projection不开始隐式双写。

### M2：激活/调用改用delivery

将现有active pointer与activation job映射到delivery binding；新写入只走新权威，旧读经compatibility view。验证同repo两scope和同cap两实现能并存/独立停用；这是数据身份变更的关键验收，值得一项高信号测试。

迁移时checkpoint、事务/幂等与回滚到旧binding必须明确。文件与DB不能跨资源原子提交时，用已有job reconciliation处理，不另造事务平台。

### M3：成功获取经验成为可复用交付描述

从已成功的少量manual cases提取依赖/模型/制品/adapter知识到版本化描述；临时输出仍留ignored state。先选一个高价值真实卡点验证复用，不扩大成universal installer，不把人工大改上游隐藏成候选能力。

### M4：一个真实宿主消费入口

用已有skill/CLI服务接入真实任务，自动产生binding和receipt；downstream能证明消费即可，不限“原样包含输出文本”。先选择自然出现的一项有价值任务，再运行；没有任务不造USED。根据消费结果反馈renewal。

### M5：切换UI与退旧路径

UI用统一portfolio/工作projection，保留旧URL/历史查看。旧repo lifecycle和重复label停止写入，再删无用兼容代码/测试。按重要集成点验证一次；不中途清历史、迁tag或push。

每阶段都可单独停止；兼容有明确退出条件，不能永久维护新旧两套权威。迁移成功按实际账本、调用、回滚、历史可读和任务消费判断，不按代码行数。

## 27. 必须保留的历史数据

- 所有固定source/artifact身份、上游claim、输入边界、原始输出、运行和清理证据。
- formal review/Opportunity各版本、预算延后、来源失败、试验失败、UNKNOWN、否定和人工gate。
- TradingAgents完整 MARGINAL/NOT_ADOPTED、有效轻量METHOD采用；不重跑，不重新放入WATCH。
- DSH原始NEGATIVE与明确canonical correction链；不能删旧记录，也不能继续把旧结果当当前有效结论。
- 手工/开发/自然运行的来源区别、真实Scheduler失败/成功链、wrapper退出和重试。
- AVAILABLE/USED/METHOD历史和每一项真实消费，包含scope、版本、用途与当时授权。
- replacement前后delivery、默认选择、迁移/回滚和retirement理由。

可以清理可再生缓存、重复生成的dashboard/library导出或过期临时工作区，但属于未来单独维护动作；保留原始证据与索引前不能删除。秘密永远不属于证据/迁移制品；本轮不读取、不hash、不复制。

## 28. 应废弃或降为历史兼容的状态语义

| 旧语义 | 推荐现行解释 |
|---|---|
| `TRIAL_ENABLED` 表示AVAILABLE | delivery AVAILABLE；trial是历史证据，不是永久使用阶段 |
| `ACTIVE_PATTERN` 既可表示参考又像采用方法 | METHOD参考/采用取决于方法证据；来源不因名字成已采用 |
| `APPROVED_WAITING_VALIDATION` 无plan/job | 只有具体待办或gate才能等待；其余机会历史 |
| `VALIDATION_FAILED` 合并环境、provider、无价值 | work失败类型与value结论分开 |
| `UNKNOWN` 作为永久排队结点 | evidence status +具体next action/blocker |
| `WATCHLIST` 无期限/条件 | 不成立；降历史；有条件才形成active watch |
| `NOT_AUTO_PREPARABLE` 候选终局 | 当前获取路线的blocker；不改变candidate价值 |
| repo级 `USED` 终态 | usage事实按delivery/method关联；历史used与当前ready正交 |
| `NO_DELTA` 用于未进入核心路径 | 仅完整且有效比较支持；环境/适配未完成是UNKNOWN |
| `IMPROVED` 同时表示ADDITIVE功能通过 | 功能结果与比较增益分列，避免命名继续误导 |

`QUARANTINED`、`STATIC_ANALYSIS_PASS`等仍可作为executor内部phase保留；不要让用户以为它们是十几种能力成熟等级。旧值保留原意，通过带版本mapper读取，不做全库强制改写。

## 29. V1 MVP边界与验收

V1不是做完全部领域，也不是成为万能自治Agent。它应做到：

1. 持续从现有多类信号形成能力/方法机会；非repo对象能真正进入理解/获取，frontier无Star门槛。
2. 一个可信portfolio：现有能力、方法、原生路线和底座分开；scope、入口、默认/可选、限制明确。
3. ADDITIVE/IMPROVEMENT/REPLACEMENT三意图；低风险路径可自动小试，有价值即可scoped AVAILABLE；明确高风险gate。
4. 少量可重用delivery类型覆盖已有成熟能力；遇到新域不会被JSON-text专用oracle全局挡住，也不承诺任意安装。
5. 一个真实宿主任务可以自然发现并调用已有能力，结果被实际消费；负面使用也可反馈，trial不冒充USED。
6. 一次完整renewal：从真实变化/使用失败到比较、并存或切换/回滚建议与执行；高影响更换仍需明确授权。
7. 后台承诺与实际运行条件一致；真实自然事件可核验；失败可恢复且用户看得懂，不用空周期绿灯掩盖停摆。
8. Control Center首屏回答获得、能用、系统已做、需要人做什么；诊断仍可深入。

验收不设采用个数、删除测试比例或领域配额。至少有跨越情报→可用交付的真实案例，以及可用交付→真实任务消费的真实案例；没有合适任务时不能以fixture替代。没有新candidate也可先完成已有高价值能力的自然消费接入。

## 30. V1.1 / V1.2 / 之后

| 阶段 | 主目标 | 有证据才扩 |
|---|---|---|
| V1 | 正确身份、低摩擦获取/使用、一个可信自然闭环、统一projection | 当前准备和消费者最真实的阻断 |
| V1.1 | 多实现并存、情境优选、同权限升级、使用驱动renewal；少量新媒体/研究交付 | 真任务暴露输入输出和质量验收需要 |
| V1.2 | 实际迁移/替换/退休与回滚；更广技术情报和用户收益仪表 | 已有使用/维护历史，避免先造最佳工具排行榜 |
| 后续 | 多宿主、凭据服务、长期记忆、复杂automation等 | 明确长期授权、付费预算、隐私与副作用合同 |

PPT、视频和UI/UX不必等“后端全部完美”才纳入；可先作为已有宿主能力进入portfolio，在真实任务里验证消费。但不在这次review或下一轮一口气实现所有域。

## 31. 产品原则与过去的“追兔子”

### 原则

1. **Value First**：获取与评审都算成本；先问用户结果，再问是否值得继续工程。
2. **Risk Proportional**：权限、数据和副作用决定gate，项目名字、行业和第三方身份不决定。
3. **Capability Growth**：主动发现未知是一等公民；Gap不是前提；低Star不是不可见理由。
4. **Continuous Renewal**：维护当前可用组合，不维护永久荣誉榜；native也能成为incumbent/challenger。
5. **Scope and Evidence**：能力、项目、实现、方法分开；功能、比较、消费和盈利/现实结果分开。
6. **Honest Uncertainty**：准备不了不等于没价值；没证收益不等于负收益；unknown不是永久停车场。
7. **Low Friction, Reversible**：低风险一次代表性验证足以可选保留；默认替换需要更多证据；USED不能造。
8. **Attention is a budget**：系统应替用户减少挑选、准备和解释，不把用户变成小工具审批员。

### 追兔子的方向

| 方向 | 何时仍合理 | 何时变成偏航 |
|---|---|---|
| code/document Gap→Probe/Repomix→interactive/controller/method studies | 了解一个具体工作瓶颈、验证假设 | 把局部失败扩为全产品暂停，并继续为未采用controller造通用工程 |
| TradingAgents provider/runtime/encoding/budget比较 | 完成用户已授权公平实验，纠正UNKNOWN | 完整MARGINAL/NOT_ADOPTED后继续优化、重跑或为沉没成本强提方法 |
| 资格、安全和状态投影细化 | 阻止实际凭据/host泄露与假采用 | 对低风险小工具重复证明“谨慎”，却不减少获取/使用成本 |
| 扩source/query | 修补真实漏检、恢复新实体与低Star路径 | 用更多GitHub覆盖替代对方法、研究、工作方式的理解 |
| 微型capability slice | 只保留可核验、独立有用功能 | 为了增长数字选择容易exact JSON验收的局部函数，忽略输入整理和下游工作 |
| 每轮batch手工激活 | 初期验证意图修正、快速探索高价值域 | 长期依赖临时helper装配，未把成功经验变产品获取/消费能力 |

我认为近期实现也有需要自我纠偏的地方：上一轮把新自动增长成功样本选成Tidelight已裁决事件的基准聚合，证明了接线和受限执行，却不能单独证明“用户金融研究能力显著提高”。它有独立可复现用途，应保留scope；**但不应因此继续优化benchmark，把一个内部评分函数当作下一阶段产品方向。** 同样，DSH依赖缺失是真卡点，也不意味着现在必须立刻继续为DSH开发依赖平台。

已有发现修复、方法吸收和ADDITIVE批次的方向是正确的。真正需要停止的是“下一失败自然成为下一架构任务”的推进方式。先选择对北极星收益最大的薄片，再决定哪个blocker值得修。

## 32. 最终推荐与下一阶段优先级

**明确推荐：能力与任务中心的本地模块化单体，保留现有executor、不可变证据和调度入口；重构portfolio/delivery身份，连接真实任务消费，再让使用驱动获取与renewal。**

最核心的五个问题：

1. 以repository为主的运行身份仍束缚多能力/多实现与更新换代。
2. 未完整认识用户已有原生路线，导致“账本新增”与“用户真实新增”混淆。
3. 获取成功知识散在临时脚本；小闭包exact JSON准备范围限制高杠杆能力。
4. AVAILABLE→真实任务消费仍需人工拼接，收益与更新反馈薄弱。
5. 产品与UI仍偏评审/资产计数，当前自然后台运行也没有达到稳定承诺。

**下一阶段首要工作不是增加新候选或立刻追当前依赖失败，而是完成一个“可信能力组合→真实任务消费→价值反馈”的纵向薄片。** 先最小登记已有native/skill参照，统一一项高价值delivery与入口，等真实任务出现后完成消费；同时把支持它的获取描述从临时helper中提取为可复用资产。具体选择依真实任务，不预定必须给Turndown/Tidelight刷USED。

主动发现和低风险获取仍是并行的一等入口；上述优先级不意味着关闭正常探索，也不意味着必须等用户先提出任务才能获得新能力。对高潜力ADDITIVE，一次代表性功能验证即可可选保留；真实任务主要决定使用收益与后续优选，而非重新成为全产品准入门槛。

仓库级激活身份是这条路线需要优先解决的结构债务；自然Scheduler失败是独立的运行可靠性问题，后续应以真实新事件有界维修，**不能在本轮偷偷继续**。若环境暂时不能承诺无人值守，产品应如实说明“满足登录/供电条件的catch-up工作器”，不通过新服务包装掩盖。

本报告没有执行迁移、删除模块、回退能力、重评采用政策、重跑TradingAgents或新增USED。现有14用户能力、3底座、4USED、2方法保留。路线应从“继续让审批流水线更完备”转到“把拥有的能力真正变为用户可调用、能受益、可更新的工作路线”。

---

## 证据索引

行号对应上述HEAD；未来代码变更可能使行号漂移。源码链接用于定位，不代替运行收据。

| ID | 位置 | 支持事实 |
|---|---|---|
| E01 | [storage.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/storage.py#L135)、[capability_intelligence.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/capability_intelligence.py#L121) | repo-keyed activation与多对多capability schema |
| E02 | [activation_worker.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/activation_worker.py#L698)、同文件`:123/:765/:772` | scoped激活、repo pointer、source冲突与特定依赖artifact路径 |
| E03 | [opportunity_intelligence.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/opportunity_intelligence.py#L25)、`:165/:214/:255` | 整profile snapshot、当前投影与reconsiderable |
| E04 | [gap_engine.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/gap_engine.py#L95)、[capability_intelligence.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/capability_intelligence.py#L388) | 真实profile与method-use |
| E05 | [trial_preparation.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/trial_preparation.py#L118)、`:145/:179/:268` | 40MB源码、32文件/600KB、Python依赖限制和准备权限 |
| E06 | [capability_routing.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/capability_routing.py#L60)、`:189/:232`、[routing说明](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/docs/CAPABILITY_ROUTING.md) | 显式任务入口、consumer与逐字消费证据 |
| E07 | [trial_semantics.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/trial_semantics.py#L181)、[execution_adapter.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/execution_adapter.py#L279) | ADDITIVE与比较/功能门槛 |
| E08 | [本轮前增长报告](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/docs/AUTONOMOUS_CAPABILITY_GROWTH_V1_20261016.md#L42)、[bootstrap报告](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/docs/CAPABILITY_BOOTSTRAP_20261015.md) | 开发/自然区分、实际批次、纠正及scope |
| E09 | [discovery配置](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/config/discovery.json)、[review_queue.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/review_queue.py#L95)、[discovery.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/discovery.py#L76) | mature/frontier、sampling与heuristic need |
| E10 | [discovery_surfaces.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/discovery_surfaces.py#L16)、[frontier_sources.json](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/config/frontier_sources.json) | 两固定社区页与当前feed配置 |
| E11 | [frontier_signals.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/frontier_signals.py#L15)、[AUTONOMOUS_INTELLIGENCE.md](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/docs/AUTONOMOUS_INTELLIGENCE.md) | 非repo signal实际范围与显式intake边界 |
| E12 | [capability_search.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/capability_search.py#L10)、`:76` | 英文token与空token匹配逻辑 |
| E13 | [opportunity_review.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/opportunity_review.py#L26)、`:44` | attention gate、ADDITIVE/REPLACEMENT/UNKNOWN、无当前任务可trial |
| E14 | [capability_flow.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/capability_flow.py#L10)、`:76` | 历史reason、WATCH期限与归档 |
| E15 | [activation_policy.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/activation_policy.py#L12)、[risk_policy.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/risk_policy.py#L6) | 双tier与真实权限维度 |
| E16 | [capability_renewal.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/capability_renewal.py#L53)、[autonomous_intelligence.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/autonomous_intelligence.py#L64) | advisory续新、cadence、无自动切换 |
| E17 | [health.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/health.py#L14)、`:158`、[Chancellor wrapper](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/run_scheduled_chancellor.ps1) | 自然增长证明、OS验证与退出记录 |
| E18 | [app.js](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/dashboard_assets/app.js#L57)、`:73/:160`、[dashboard_read_model.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/dashboard_read_model.py#L660) | 首页/能力/机会的实际信息层级 |
| E19 | CURRENT_PROJECT_STATE.md（local evidence, not published: `docs/CURRENT_PROJECT_STATE.md`）、[中文README](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/README.zh-CN.md#L31)、[旧value说明](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/docs/VALUE_FIRST_ACQUISITION.md#L41)、[旧risk说明](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/docs/RISK_TIERS.md#L51) | 9月2日snapshot及已过时全局语句 |
| E20 | [搜索quality测试](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/tests/test_capability_search_quality.py#L30)、[UI源码测试](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/tests/test_dashboard_assets.py#L12)、[字段测试](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/tests/test_review_queue.py#L17) | Test Diet具体低信号候选 |
| E21 | [secure_execution.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/secure_execution.py#L38)、`:224`、[tiered_execution.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/tiered_execution.py) | execution contract、环境剥离、artifact/network边界 |
| E22 | [autonomous_intelligence.py](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/src/pti/autonomous_intelligence.py#L17)、`:346/:452/:528` | 共享预算、backlog重评、周期及origin |
| E23 | [方法机制](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/docs/EVIDENCE_CONDITIONED_SYNTHESIS.md)、方法试验报告（local evidence, not published: `TECHCHANCELLOR_METHOD_DISTILLATION_REPORT.md`） | 局部方法收益与事实质量边界 |
| E24 | 历史proactive重定向报告（local evidence, not published: `TECHCHANCELLOR_PROACTIVE_CAPABILITY_INTELLIGENCE_REORIENTATION_V1_REPORT.md`）、[未来usage设计](https://github.com/zhaoruijiang9/tech-chancellor/blob/28842793194e2c4bc8a8e71d429f5e334e8a040a/docs/design/CAPABILITY_USAGE_EVENT_FUTURE.md) | 历史Gap外溢已认定修正、usage长期设计债务 |

| 运行证据 | 位置/检索依据 | 本轮读到的内容 |
|---|---|---|
| R01 | `state/intelligence.db`只读profile、personal_states、activation、method_evidence、invocations | 14+3/4/2；历史真实消费；quick_check=ok |
| R02 | `state/opportunities/*.json`、`state/capability-flow.local.json`经现有read-only投影 | 79观察→49机会、全部comparison_stale、3个active watch |
| R03 | `state/opportunity-trials/*.json`，25份 | 重复/复用/纠正需区分；实际输出与价值结论 |
| R04 | `state/autonomous-growth-20261016/`与`state/autonomous-loop/`、`state/trial-preparation/` | 三个DEVELOPMENT周期、DSH correction、准备限制、全suite日志 |
| R05 | TaskScheduler Operational，10月16日；事件record 105164/105184–105186/105441–105442，106834–106839；TaskInfo | 两个最新自然运行instance与非零action链 |
| R06 | DB scan/stage_b/upstream runs，`reports/prefilter_latest.json`，`state/background-runner.jsonl` | 晚间41请求/12候选/8限流；早间中断；历史run分类 |
| R07 | `state/bootstrap-20261014/`、`state/expansion-20261015/`、`state/high-leverage-20261015/`，已确认Git ignore | 手工准备/组装/激活知识；只读，未执行helper |
| R08 | 现有DashboardServer只读临时预览，首页/库/短音频详情；1440×1000和390×844 | UI呈现与范围/入口；预览随后停止、浏览页关闭 |
| R09 | Git log、status、tag、tracked file/AST清点 | HEAD/干净起点、历史路线、源码/测试规模与报告新增范围 |

### 当前三个真正 active WATCH

| 对象 | 缺什么 | 重新处理条件 | 期限 |
|---|---|---|---|
| LiteParse | 当前固定产物需GLIBCXX_3.4.31 | 匹配既有底座的固定兼容产物，再用原三份合成PDF | 2026-11-05 00:00 +08:00 |
| mem0 | 自建agent跨会话消费者与纯合成偏好任务 | 消费者与合成输入具备，先比较既有记忆 | 同上 |
| Ruflo | 长期多代理路由/共享记忆消费者 | 明确协调任务、固定无凭据临时对照路径 | 同上 |

其他旧WATCH recommendation没有有效条件时已是history，不能说仍有9个active watch。到期动作当前是ARCHIVE_UNLESS_NEW_EVIDENCE，并非自动完整重评；未来应区分到期停止观察与真的进行了重评。TradingAgents旧观察即使在历史投影出现RECOMPARE，也不构成重新开放其已完成工具试验。

## 附录 A：全部51个测试文件的价值审查清单

标记：业务=核心行为；边界=权限/输入/副作用；完整性=数据/历史/迁移；自动化=幂等/恢复/后台；回归=已发生或具体失效；低信号候选=需合并/重写，不表示本轮已删。一个文件可有多种性质，表中不把分类计数相加充当测试收益。

| 文件 | test方法数 | 主要价值 / 处置建议 |
|---|---:|---|
| test_activation_pipeline.py | 5 | 业务/边界；保留主journey，随统一activation合并旧层 |
| test_activation_policy.py | 3 | 边界/权限语义/幂等；保留行业不等于权限回归 |
| test_activation_runtime.py | 6 | 业务/USED边界；与worker重复gate合并 |
| test_activation_worker.py | 7 | 自动化/完整性/回归；保留真实phase恢复、archive拒绝、迁移 |
| test_autonomous_intelligence.py | 19 | 自动化/新实体/来源权限/重评幂等；核心保留，减少相似packet fixture |
| test_background_recovery.py | 19 | 自动化/完整性/真实退出；优先保留，不以mock替代OS证据 |
| test_bootstrap.py | 2 | 完整性/空安装；保留 |
| test_bounded_retrieval.py | 10 | 研究controller预算/证据；脱离主产品时移独立回放组 |
| test_candidate_pipeline.py | 21 | 业务/幂等/边界；统一work item后合并旧handoff排列 |
| test_capability_intelligence.py | 6 | 概念多对多/方法证据/迁移；保留，增加身份迁移行为替代schema细节 |
| test_capability_library.py | 2 | 派生卡片；统一projection后合并 |
| test_capability_operationalization.py | 20 | consumer material use与边界；保留真实消费主journey，合并index特例投影 |
| test_capability_routing.py | 5 | 不适用/原生优先/消费/幂等/slice；核心保留 |
| test_capability_search.py | 4 | 只读/public输出；保留契约 |
| test_capability_search_quality.py | 3 | 2项弱ranking/确定性断言；重写区分性与中文行为，保留无关任务拒绝 |
| test_capability_trial.py | 12 | 真实高风险、source/receipt、trial不等采用；保留，合并重复gate |
| test_cli_safety.py | 2 | 根路径和discovery无执行；保留 |
| test_core_genericization.py | 15 | 多数边界/完整性；defaults重复、heuristic字段保护随模型简化退出 |
| test_dashboard_assets.py | 2 | 有真实点击回归但源码锁定；换行为保护，删除具体拼写约束 |
| test_dashboard_cli.py | 4 | loopback/public入口；保留边界，合并静态脚本字面检查 |
| test_dashboard_read_model.py | 7 | 空库/状态与历史正确性；合并至统一projection |
| test_dashboard_server.py | 5 | loopback/转义/受限反馈；保留public contract和边界 |
| test_discovery_fairness.py | 9 | frontier/new entity/去重/预算公平；核心保留 |
| test_execution_adapter.py | 16 | 执行与功能/cleanup/source绑定；保留，文本专用分支退役时删其细节测试 |
| test_frontier_signals.py | 10 | 非repo、feed身份/注入/幂等/迁移；保留协议边界而非只保护某vendor |
| test_gap_engine.py | 42 | 部分完整性/需求与消费核心；大量旧确认/选择/schema随Gap降为need入口重构 |
| test_health.py | 6 | 自然/手工、历史保留、OS事实；保留，最终用真实事件确认 |
| test_human_library.py | 9 | 参考不等采用、pending真实性；统一projection后合并 |
| test_human_toolbox.py | 2 | 派生MD/字段字符串较多；保留生成契约，删重复语义测试 |
| test_observability.py | 2 | append-only与observations/notification历史；保留完整性 |
| test_opportunity_intelligence.py | 11 | 无Gap/无当前任务/非repo/只读/防tamper；核心保留 |
| test_phase15.py | 5 | enrichment/public packet/feedback；合入当前相关模块，退出阶段名 |
| test_phase2.py | 6 | 下载/静态分析/决策注入；保留边界，与新版source政策去重复 |
| test_proactive_trial_renewal.py | 15 | 无Gap试验、scope激活、批次继续、renewal不假采用；核心保留 |
| test_protected_access.py | 4 | 独立授权/路径/过期；保留 |
| test_release_safety.py | 11 | secret扫描、默认不授权、空安装、迁移；边界保留，静态文案合发布检查 |
| test_review_queue.py | 8 | 星数变化不深评/实际变化/优先级；保留，删独立字段membership trivia |
| test_risk_activation_integration.py | 7 | 完整链路真实gate；保留代表入口，减少重复排列 |
| test_risk_library.py | 7 | 未知不假执行/USED/资格；统一projection后合并重复 |
| test_risk_policy.py | 7 | 实际权限矩阵；集中保留规则，此处承担参数覆盖 |
| test_runtime_hardening.py | 8 | claim/complete/lock与crash恢复；保留 |
| test_secure_execution.py | 15 | image/source/secret/资源/资格；保留真实硬边界 |
| test_solution_qualification.py | 13 | 历史/来源/独立gate有价值；旧qualification多状态随主路径退出而删并 |
| test_source_archive_review.py | 9 | traversal/symlink/alias/PAX等真实攻击面；保留，不以“排列”随意删除 |
| test_suite.py | 15 | 存储/rename/发现失败/报告；分入现行职责，删除过时heuristic排名细节 |
| test_tiered_execution.py | 13 | lock/依赖/构建运行分离/制品边界；保留，特定repo预算迁到delivery验收 |
| test_tradingagents_trial.py | 3 | 实际费用/secret/固定历史数据边界；隔离实验回归，不扩benchmark |
| test_trial_preparation.py | 4 | additive功能与比较/qualifier/预算前拒绝；保留，别回到recipe内部shape计数 |
| test_upstream_intelligence.py | 14 | baseline不假变化、失败不覆写、cadence、delta；保留关键renewal正确性 |
| test_upstream_review.py | 5 | 有限source review、失败保留、更新不假升级；保留，未来接真实切换验收 |
| test_windows_shortcut.py | 3 | 用户入口/Windows兼容；保留一项实质回归，合并ASCII/字符串细节 |
| **总计** | **458** | **本轮未增删、未重跑；未来按职责合并与真实风险瘦身，不设比例** |

## 附录 B：生产模块审查边界

本轮66个Python模块均作结构/职责清点；关键数据流以源码和运行证据交叉核对。完整清单按现有职责归组如下，避免把“读了近期报告”误称为完整架构审查。

- 入口/配置：`__init__`、`entrypoint`、`cli`、`bootstrap`、`local_config`、`models`、`registry`、`windows_shortcut`。
- 发现/评审：`discovery`、`discovery_surfaces`、`github_api`、`policy`、`review_queue`、`candidate_pipeline`、`reporting`、`chancellor`、`chancellor_contract`、`stage_b`、`packet_lifecycle`、`background_queue`。
- 主动情报：`frontier_signals`、`opportunity_intelligence`、`opportunity_review`、`autonomous_intelligence`。
- 能力/方法/使用：`capability_intelligence`、`capability_library`、`capability_search`、`capability_flow`、`capability_invocation`、`capability_routing`、`human_library`、`human_toolbox`。
- 需求/qualification：`gap_engine`、`gap_discovery`、`solution_qualification`。
- 获取/运行：`activation_policy`、`activation_runtime`、`activation_readiness`、`activation_worker`、`capability_trial`、`autonomous_trial`、`trial_preparation`、`trial_semantics`、`execution_adapter`、`common_runtime`、`dependency_build`。
- 执行边界：`secure_execution`、`tiered_execution`、`risk_policy`、`risk_library`、`policy_facts`、`protected_roots`、`protected_access`、`quarantine`、`static_analysis`、`source_archive_review`、`runtime_lock`。
- 续新/存储/UI：`capability_renewal`、`upstream_intelligence`、`upstream_review`、`storage`、`health`、`dashboard_read_model`、`dashboard_server`。
- 独立历史研究：`bounded_retrieval`、`tradingagents_budget`。

已知文档问题：根目录历史报告、tracked docs、ignored个人runtime报告和现行规范交错；没有找到一份足以统领当前行为且同步到最新HEAD的单独“产品宪法”。README中“不会直接运行候选/改变拥有能力”、旧value文档“Only a useful real paired evaluation”等语句与最新ADDITIVE自动路径不一致。下一阶段应整理权威，而非再新增一份与旧文档并列的长期规则。

## 交付核验

本报告的完成标准是覆盖用户要求的32项、重要判断可定位、事实/推断/建议分开、工作区仅新增报告。它不是新架构已经实现的声明。最终核验HEAD仍为28842793194e2c4bc8a8e71d429f5e334e8a040a，tracked diff为空，工作区只有本报告未跟踪；45个本地文件链接均存在，51文件/458测试清单与AST一致。当前代码与历史采用均保持；没有commit、push、release或tag移动。
