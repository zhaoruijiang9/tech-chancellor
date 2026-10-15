# Capability Expansion Sprint — 2026-10-15

START_HEAD = 5d9726a1db6c6afaf7fdff00a51fd7909281363b。起始工作区干净。Capability Bootstrap 结论保留；未重审采用政策，未重跑 TradingAgents / VecMem。

## 结果

审查 7 个新仓库对应的具体用途：6 条有独立价值的潜在能力方向，4 条完成实际验证和有限范围交付，2 条 UNKNOWN；另 1 条搜索适配器 NO_ACTION。不是 7 个已验证高价值项目，也没有把目录条目、API 数量或仓库功能数计成能力数。

新增 4 AVAILABLE，分属图网络、精确数学、约束决策、地理空间计算。它们提供确定的计算机制与可复用调用契约，超出当前文本提取、架构展示、规格恢复、技能目录和会话分支的用途。通用模型/临时 Python 与部分任务重叠，不声称用户以前完全无法计算，也不要求这些新增入口全面胜过模型。

CURRENT_PROFILE = **14 AVAILABLE = 11 用户能力 + 3 执行基础设施；4 USED；2 ADOPTED METHOD**。本轮之前为 10 / 3 / 2。

| 新增能力 | 已跑通的功能范围 | 实际检查 | 主要边界 |
|---|---|---|---|
| DIRECTED_GRAPH_ANALYSIS / NetworkX 3.5 | 公开有向边列表的 SCC、环证据、拓扑序、非负权最短路径、下游影响 | 两组输入：最短路径距离 6，影响节点与预期一致；第二组发现 A/B/C 环，正确判断 D→A 不可达 | ≤200 节点 / 1000 边；简单有向图，重复边沿用上游 DiGraph 的覆盖语义；不做源码扫描、绘图或依赖 SciPy 的算法 |
| EXACT_SYMBOLIC_ALGEBRA / SymPy 1.14.0 + mpmath 1.3.0 | 有理数方程组与多项式精确演算 | 4×4 行列式 209；精确解 1/3、2/7、-5/11、13/17，残差全零；另验证奇异矩阵及积分求导回验 | 矩阵 ≤8×8、多项式次数 ≤8；结构化数字输入，拒绝任意表达式解析和代码执行；不代表完整 SymPy |
| BOOLEAN_CONSTRAINT_OPTIMIZATION / Logic Solver 2.0.1 | 互斥、依赖、析取、合取约束的可行性与布尔加权最小成本选择 | 最小成本 5，选择 local/index；冲突约束返回不可满足 | ≤64 声明变量 / 256 约束；结果对应实际涉及的变量；不做一般整数规划、日历安排或 unsat-core 解释 |
| OFFLINE_GEOSPATIAL_MEASUREMENT / Turf 7.4.0 的三个模块 | 有效 WGS84 多边形面积、带孔点归属、大圆距离 | 四点内外/边界结果 true/false/false/true；赤道一度距离约 111.195 km；球面面积与独立公式一致 | ≤100 点 / 1000 顶点；输入须为有效几何；不做修复、导航服务、椭球精密测绘或设备定位 |

四项都沿用现有 route_task → execute_task → invoke_scoped。正式入口实际执行成功；相同 task receipt 的回放不重复执行。四项新能力当前均 **NOT_USED**：验证和路由检查目的为 TRIAL，不是用户工作成果。

## 真实使用

AAS 的 VERIFIED_SKILL_CATALOG_COMPOSITION 自然参与了本轮候选研究。通过现有正式入口检索 SymPy、NetworkX，实际读到的技能正文被用于选择功能范围、设计精确残差/微积分回验、环/影响/最短路径检查，并被后续试验设计消费。交付和原始输出绑定见 [选题研究记录](CAPABILITY_EXPANSION_RESEARCH_20261015.md)。现有 record_consumption 验证输入、输出、真实任务、交付包含关系及摘要后写入 USED。

NEW_USED = **1（AAS）**，不是两条检索就增加两个能力。两次有帮助的消费各自保留任务证据。宽泛 optimization/research 查询返回广告/Apify 技能，未帮助选题，不计 material use；一次多结果调用超出 64 KiB 输出边界、一次 geospatial 无结果造成空栈错误，也不计 USED。目录不是语义适配 oracle，未运行或安装检出的技能。

Turndown 未出现自然 HTML 转换任务，保持 AVAILABLE / NOT_USED。Codedown、Archify、Radar 和两项 adopted METHOD 未回滚；未为本轮制造额外消费。

## 其余候选

| 候选与具体路径 | 结果 | 实际原因及后续条件 |
|---|---|---|
| [Scrybe](https://github.com/coroboros/scrybe/tree/5f4fa3f1c2fc327886f75f123827e29a3e7e2873)：本地语音转写 | UNKNOWN / PREPARATION_NOT_EXECUTED | 已核验源、模型注册表和发布制品清单；最小官方模型 77,691,713 bytes，超过现有构建制品单文件 64 MiB 限制。本轮未下载模型/运行二进制，也未修改资源平台。真实音频需求出现后优先解决这个具体模型文件准备限制；不是候选价值差或需要凭据 |
| [PaperLens](https://github.com/vanthree31/PaperLens/tree/736af5af98c659153182ceefa5aee46e166055cb)：多来源论文研究 | UNKNOWN / CORE_NOT_EXECUTED | 读到 12,000+ 行搜索模块及依赖，公共来源与代理/认证来源共存；本轮没有验证公共搜索/去重/引用图。43 库、大学访问和离线 AI 均不算已获得。需选择一个真实公共研究任务再限定适配器；公共无凭据路径不继承认证路径的 Human Gate |
| [Hirara](https://github.com/lucasdmarshall/Hirara/tree/8f1baac9e2955befe061eac9992af44eebf11520)：SearXNG 搜索适配器 | NO_ACTION | 原始代码明确只有 SearXNG 后端，额外需要常驻搜索服务；相对现有搜索入口没有本轮可证明的独特增量。只结束该搜索片段；其他 OCR/PDF/Office/音频模块未验证，未作整仓库否定 |

三个处置均已通过现有 Opportunity journal 留存，未创建没有观察条件的 WATCH，未制造 trial/adoption。既有 VecMem UNKNOWN 保持不变。

发现依据包括近期 GitHub 搜索、现有候选/画像、实际 AAS 目录内容、原仓库源代码和公开 release/npm 元数据。成熟库与低传播候选并存：Logic Solver 149 stars、Scrybe 2、Hirara 5；stars 仅记录证据，没有可见性门槛。NetworkX 选择兼容现有 Python 3.11 的固定 3.5 版本；没有把较新分支的 Python 3.12 要求当作候选失败。

## 固定来源与交付

| 实现 | 实际固定 revision |
|---|---|
| [NetworkX](https://github.com/networkx/networkx/tree/4fa222d2fb157e1b7f8c753c9f92e5907d1ddeb4) | 4fa222d2fb157e1b7f8c753c9f92e5907d1ddeb4 |
| [SymPy](https://github.com/sympy/sympy/tree/16fa855354eb7bcabd3fe10993841e03b1382692) | 16fa855354eb7bcabd3fe10993841e03b1382692 |
| [mpmath](https://github.com/mpmath/mpmath/tree/b5c04506ef0cd4a1f1213f8389ee21c9c3551582) | b5c04506ef0cd4a1f1213f8389ee21c9c3551582 |
| [Logic Solver](https://github.com/meteor/logic-solver/tree/aa1a5d010ffb2f1e1e9077caf3f2c8a46ca80d04) | aa1a5d010ffb2f1e1e9077caf3f2c8a46ca80d04；npm 2.0.1 的 gitHead |
| [Turf](https://github.com/Turfjs/turf/tree/22acbd806adb80eece91b7fc43589d5d7788e815) | 22acbd806adb80eece91b7fc43589d5d7788e815；v7.4.0 release tag；npm SRI 绑定实际执行分发包 |

Python 两项保留原始固定源码和依赖源码，排除上游测试/基准文件，没有修改核心逻辑。Node 两项采用固定版本、已审查 SRI lock 和禁用 lifecycle 的构建；Turf 仅安装 area / distance / boolean-point-in-polygon 及锁定传递依赖。运行时全部离线、无凭据、无宿主写入挂载。沿用 common runtime authority、现有资源上限、销毁与回滚。

Activation jobs = 10 / 11 / 12 / 13。完整本地证据位于 `state/expansion-20261015/<NetworkX|SymPy|LogicSolver|Turf>/`：prepared/staged、输入、每次 runtime/output、receipt/saved、activation、invocation.verified；失败与准备记录保留。`reports/scoped-capabilities/` 保留受限调用输出。上游许可证保留在 managed version 旁。全部 runtime/state 不进入 Git。

### 使用入口与公开输入例子

调用方选择真实任务，在 `state/public-inputs/*.json` 暂存公开输入，通过已有 use-task 入口声明对应 desired_output。下列只是契约示例，不是 USED。

- GRAPH_ANALYSIS：`{"edges":[{"source":"A","target":"B","weight":2}],"source":"A","target":"B","impact_node":"A"}`。
- EXACT_ALGEBRA_RESULT：`{"matrix":[[2,1],[1,3]],"rhs":[1,2],"coefficients":[6,-5,1]}`，多项式系数按常数项到高次项排列。
- CONSTRAINT_SOLUTION：`{"variables":["A","B"],"constraints":[{"op":"exactlyOne","terms":["A","B"]}],"costs":{"A":2,"B":5}}`。
- GEOSPATIAL_MEASUREMENTS：`{"polygon":[[[0,0],[1,0],[1,1],[0,1],[0,0]]],"points":[[0.5,0.5]],"distance":[[0,0],[1,0]]}`，坐标顺序为经度、纬度。

## 工程与验证

没有新增平台、数据库、调度器、risk tier、自动采用状态机或通用包管理/依赖准备类型。新增四个薄调用入口和既有 consumer/default 元数据。仅修复三个实际集成问题：

1. 真实消费校验遗漏已支持的公开 JSON 输入；保持 input/output/downstream 摘要和幂等条件。
2. V1 无构建路径没有 artifact_cleanup 字段，被 scoped 调用误拒绝；与已有 trial 路径一致标记 NOT_CREATED，不伪造构建清理。
3. 中文用途描述下，英文 capability ID 未拆词导致已拥有能力漏检；复用现有词法检索，拆分下划线，不新增语义 router。

两项新增回归分别保护 JSON 真实消费/回放与 V1 已激活调用；检索断言扩展既有场景。未为算法 API 堆积排列组合单测；候选功能以实际隔离输出和独立事实核验。focused 24 PASS；完整 suite 结果见本轮最终记录。7 组候选功能输入均 PASS；4 个 retained routing 入口 PASS；trial 调用前后画像一致。V1 回执错误的失败记录保留，修复后真实重跑，未冒充原结果。

当前 read model 显示四项 operational scope；英文对应能力查询均首先返回真实 TRIAL_ENABLED slice。数据库 quick_check = ok；Opportunity/trial journal 解析错误 0；重复 usage 0；本轮容器/受控网络残留 0；config/defaults 一致。

最终 FULL_SUITE = **456 PASS / 117.340 s / exit 0**；新增 2 项真实故障回归。开发期 focused 24 PASS，检索回归最终按用户可见的召回结果验证（focused 2 PASS）。最后词法修正前另一次集成检查 456 PASS / 118.629 s；修正后完成上述最终完整检查，没有在每个小改动后运行完整 suite。

## 增长速度与下一步

这次已从上一轮三个既有候选的资格讨论，转成同批四条新用途的实际获取，说明现有链能承载批量扩张。但本轮是用户授权下 Codex 主导的批处理；没有多日自然后台采用数据或可比较的长期时间基线，不能据此宣称无人值守能力增长速度已被证明。

最大的能力空白仍是从现实输入获得内容并完成闭环：音频转写、公共论文搜索/交叉来源研究，以及可在真实任务中消费这些输出的路径。当前新增计算入口不能代替这些能力。下一步优先继续扩大能力面，集中解决一个高价值现实输入路径；仅在真实工作遇到需求时深化本轮计算能力。不要再次精修已有候选或制造 benchmark / USED。

LOCAL_COMMIT = YES；PUSH = NO；AUTO_PUSH = NO；NO RELEASE；v0.2.0 保持 e19578ce62a085fdcee66e76f352f951e217237c。

WORKTREE = D:\personal-tech-intelligence。Secret 未读取，无付费 API。D:\money = NOT ACCESSED / NOT SCANNED / NOT MOUNTED。
