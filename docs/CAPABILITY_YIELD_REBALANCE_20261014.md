# Capability Yield 维护结果 — 2026-10-14

评审吞吐与读模型已修正；本轮没有新增用户能力，也没有把准备失败写成候选价值失败。

| 项目 | 真实结果 |
|---|---|
| START_HEAD | dca1909cac975aabbf9f56cb9eccaca05187c4f5；开始时 clean |
| UNIQUE_EXTERNAL_PROJECTS_SEEN | 206 个已解析 GitHub repository ID；另有 11 个未解析名称线索。217 是名称线索并集，不把它冒充 217 个已确认独立项目。迁移仓库也不能算新能力。 |
| FORMALLY_REVIEWED | 修复前 39，验证后 46 个唯一 GitHub 项目；104 条旧复评、888 条来源命中均不重复计数。 |
| UI_REVIEWED_COUNT_SEMANTICS | 原先只读 legacy chancellor_decisions，因此停在 28。现在按 repository ID 合并 legacy 与 COMPLETE 且 projection_complete 的 Stage-B 收据；纯建议记录、模型/平台信号和重复复评不计入项目数。来源卡片总数 50 也不是正式评审数。 |
| USER_CAPABILITIES | 4：Codedown、Turndown、Archify、Composio skill index |
| INFRASTRUCTURE_CAPABILITIES | 3：离线沙箱、受限依赖执行、受控公共联网 |
| USED_USER_CAPABILITIES | 3：Codedown、Archify、Composio；Turndown 仍 NOT_USED |
| ADOPTED_METHODS | 2：BMAD_VERIFICATION_LOOP、EVIDENCE_CONDITIONED_SYNTHESIS；本轮未变 |
| ARCHIVED_TOTAL | 基线合并后的历史项目 33；旧 UI 仅展示其中 legacy 的 23。当前历史 31、active WATCH 3，分开展示。 |
| ARCHIVE_REASON_BREAKDOWN | 基线主阻点标签：NO_REAL_DELTA 7、NO_CURRENT_TASK 13、COMPATIBILITY_UNKNOWN 4、LOCAL_BENEFIT_UNKNOWN 4、NEEDS_REPRESENTATIVE_TRIAL 4、DUPLICATE_SUPERSEDED 1。它们是证据解释标签，非新状态机，也不表示每个项目只有一个归档原因。 |
| ARCHIVED_DUE_TO_NO_CURRENT_TASK | 13 个主标签；部分还同时存在权限、服务或集成成本，不能把它们全部视为可自动执行。 |
| ARCHIVED_DUE_TO_UNKNOWN | 8 个明确兼容性/本地收益 UNKNOWN，另 4 个缺代表性验证；共 12 个未解决验证问题。 |
| REAL_NEGATIVE_EVIDENCE_COUNT | 4 个独立项目有实际 MARGINAL 比较：Repomix、Probe、Defuddle、TradingAgents。这是不足收益的真实对照，不冒充 4 个 NEGATIVE outcome。NO_REAL_DELTA 标签的其余 3 个是机制/重叠评审，不冒充实际失败试验。 |
| TRIAL_RECOMMENDED_BEFORE | 生命周期内 5 个唯一 Opportunity 项目曾明确推荐 trial；另外 3 个 legacy CANDIDATE_FOR_QUARANTINE 是隔离准入建议，分列而不混计。当前推荐中的 Turndown 已验证采用，OpenSpec、diagram-design 尚有准备阻点。 |
| TRIAL_EXECUTED_BEFORE | 专门比较记录证明 6 个项目进入有效工作流：Repomix、Probe、Turndown、Defuddle、TradingAgents、backtesting-engine 的成本组件。Liteparse 有失败执行尝试，价值 UNKNOWN；Kit 的构建失败不算有效候选工作流。Codedown、Archify、Composio 另有既有资格/实际使用证据，不以安装或 smoke 冒充新增比较。 |
| ROOT_CAUSE_OF_LOW_YIELD | 固定 review≤3 / 新发现 handoff≤2；未被取样的已观察实体没有后续 handoff；Opportunity 读模型最多返回 20；UNKNOWN/attention=false 容易消失为历史；单个 unsupported preparation 提前结束整个 trial 批次；准备器实际只支持 HTML→Markdown、HTML→Text、JSON 格式化。 |
| STAGE_B_CHANGE | 明确无当前任务/未知本地收益不构成终局拒绝；有具体潜在增量、代表性公共输入和低权限路径时可推荐 trial。采用仍须实际净增益，USED 仍须下游消费；工具执行权限由已有独立事实和计划决定。 |
| PROJECTION_CHANGE | UNKNOWN 历史显示可重新评审；无观察条件仍是 history，不制造永久 WATCH。准备契约缺失显示待验证；独立权限 Gate 单列；真实负结果和已迁移来源不自动平反。 |
| REVIEW_THROUGHPUT_CHANGE | 默认 900 秒 / 最多 12 次模型调用，按实际积压消费；配置可调且有上下界。复用原 Stage-B 队列与新实体名额。显式 --limit 仍可限缩；原 wrapper 默认不再强行传 3。公共 metadata 预算在同一周期扣除已有调用，耗尽保留积压而不使整个周期异常中止。 |
| AUTO_TRIAL_CHANGE | 默认批次 600 秒、最多 4 次执行 / 6 次准备；时间在安全步骤之间检查，各执行仍有原有进程/容器资源与超时限制。unsupported 可继续后续项目；实际基础设施故障/不确定执行仍停止并保留收据。试验后再处理采用，避免第一个采用使整批输入快照过期；采用绑定检查不放宽。 |
| HISTORICAL_CANDIDATES_REOPENED | 首批 Flow-Next、Extract2MD、Defuddle CLI，原评审完整保留。Defuddle CLI 被识别为已迁移来源，显示归档且不再重复 trial；采样也已排除这种显式迁移项。没有重跑 Defuddle 核心、Repomix、Probe、Turndown 或 TradingAgents。 |
| REAL_VALIDATION_REVIEWS | 第一周期 12 次；修复 manifest 404 分类后，用 limit=1 接续原队列 1 次。共 13 份正式评审 / 12 个唯一来源，其中 11 个 GitHub 项目与 1 个平台来源；7 个 GitHub 项目首次完成正式评审。没有新 discovery 搜索。 |
| REAL_VALIDATION_TRIALS | 0 次候选执行；接续批次实际尝试 6 份准备计划，均未达到可执行契约。不能把 preparation 或模型评审计成 trial。 |
| REAL_VALIDATION_ADOPTIONS | 0；没有虚构 AVAILABLE、USED 或方法采用 |
| CURRENT_USER_CAPABILITIES | 4 |
| CURRENT_INFRASTRUCTURE | 3 |
| CURRENT_USED | 3 个用户能力 |
| CURRENT_METHODS | 2 adopted methods |
| DASHBOARD_SEMANTICS | 用户能力 / 底座 / 方法分区；正式评审 46；待验证 10、独立 Gate 1、历史 31、active WATCH 3。历史分为可重新考虑及真实拒绝/其他历史，详情显示依据。保持原布局。 |
| ACTUAL_CAPABILITY_GAIN | 0。获得的是评审流转修复与具体可执行契约诊断，尚未获得新工具能力；不宣称 Capability Yield 已全面解决。 |
| REMAINING_BLOCKER | 从研究/检索/工作流候选的公开 API 与临时工作区契约形成可执行计划，现有三种文本操作接不住它们。下一步应只选一个具体候选完成窄契约，不建立通用框架、不继续扩发现。自然 Scheduler 的非零结果也保留，见下文。 |
| TESTS | 完整 suite 只运行一次：451 个，450 通过、1 个打包默认配置同步失败。已同步源/打包示例并定向复测 15 通过；集成 focused 57 通过，随后历史语义、权限、projection 与 budget focused 49 通过。新增测试仅 3 个，其余扩展既有真实回归测试；不把未重跑的完整 suite 写成全绿。 |
| LOCAL_COMMIT | YES，提交后由 Git 确认具体 hash |
| WORKTREE | D:\personal-tech-intelligence；原工作目录 |
| PUSH | NO；AUTO_PUSH=NO；NO_RELEASE；v0.2.0 不移动 |

## 真正的流量与阻点

首次正式评审的七个项目为 Athena-Public、agentic-awesome-skills、nanobot、VecMem、TraceDecay、Kition、RayCodes_HeadroomPonytail。它们获得试验建议，而非因为 UNKNOWN 被直接判坏；建议仍不构成执行授权或已验证价值。两份书目续新记录保留为参考，不增加采用。

准备结果保留原始收据：Flow-Next、Kition、VecMem、RayCodes 没有支持的 manifest；TraceDecay 根 manifest 缺发布 version；nanobot 超过 bounded source 输入大小。Athena、OpenSpec、diagram-design 的具体检索/工作区/方法契约也尚未落入现有文本准备路径。Extract2MD 的独立权限审查继续生效；平台公告不能被当成免费、无凭据的 GitHub 工具执行。

因此，本轮零 trial 的原因不是“已经证明这些候选差”，也不是继续要求当前用户任务、大 benchmark 或收益先验保证，而是可执行准备契约缺口。缺口留在待处理列表，不改成 MARGINAL/NONE。

实测还定位了一个具体工程错误：package.json 与 pyproject.toml 都为 404 时，被标成 PREPARATION_UNAVAILABLE，导致整个批次停下。现在标成 NOT_AUTO_PREPARABLE / NO_SUPPORTED_NODE_OR_PYTHON_MANIFEST；提升准备缓存版本以保留旧故障证据并应用修正，不重放已执行候选。

## 自然运行没有被手动成功覆盖

2026-10-14 10:44:23 CST 的 Chancellor 自然实例 {23431c27-1f1a-4741-b8da-39206d7efcde}，event 201 / record 97054，结果 2147942401（0x80070001），LastTaskResult=1。原周期 opportunity-8d3d5a49f93f 的 collection、frontier 和 Stage-B 成功，但 diagram-design 准备返回 HTTPError / PREPARATION_UNAVAILABLE，整体 PARTIAL_FAILURE。旧收据未保存 HTTP 状态，不能仅凭异常名认定服务停摆。已复现并修正“缺 manifest 的 404 被当成基础设施故障”这一实际代码错误；它是否覆盖该自然失败，仍需后续自然运行证明。不修改 Task definition。

Radar 2026-10-13 20:30 的自然任务也保留失败记录：event 201 / record 95995，LastTaskResult=1。本轮未扩展到 Radar 来源故障修复。Chancellor 下一自然 trigger 是 2026-10-15 03:30 CST；修正后的手动 bounded cycle 为 SUCCESS，**不是自然 PASS**。

## 证据与成本

本地审计证据位于 state/capability-yield-20261014：before.db、audit.before.json、archive-audit.json、validation.json、validation-continuation.json、final-audit.json、suite.stderr 与 focused logs。原机会、试验、负结果、方法与使用记录保留。

没有新增 DB 表、risk tier、scheduler、source、query、runtime、evaluator 或 recipe shape；代码复杂度有所增加，主要为积压 handoff、预算与读模型，不能宣称净简化。三种已有文本操作与共同 runtime 保持现状。

D:\money = NOT ACCESSED / NOT SCANNED / NOT MOUNTED。Secret 未读取，无新增付费候选 API 调用。后台子进程继续 windowless 并保留日志/退出码。
