# Capability bootstrap — 2026-10-14 / 2026-10-15

START_HEAD = 82ee507b2fb12183fbb45901267e27ee36618a2a

ADOPTION_SEMANTICS_BEFORE = 代表性试验也倾向要求净胜人工/模型基线；窄路径 MARGINAL 会关闭整个同源 Opportunity。

ADOPTION_SEMANTICS_AFTER = AVAILABLE 是通过真实功能验证、值得保留的可选调用能力。低风险 ADDITIVE 需明确新增功能、代表性输出和可接受成本；REPLACEMENT 仍需对现有能力有净改善。它不代表默认工具、最佳方案或长期赢家。

USER_CAPABILITIES_BEFORE = 4

CANDIDATES_IN_BATCH = OpenSpec / agentic-awesome-skills / nanobot / VecMem

| CANDIDATE | CAPABILITY_TYPE / CORE_DIFFERENTIATOR | CORE_PATH_TESTED / REAL_VALIDATION | DECISION / WHY |
|---|---|---|---|
| Fission-AI/OpenSpec | ADDITIVE：可移交、可程序查询的规格变更与恢复状态 | 第一个离线容器产生 proposal/spec/design/tasks 检查点，销毁后由另一个容器恢复；制品逐字一致，CLI 再次报告 2 项任务中 1 项完成、1 项待核验；validate 通过 | 有限范围 AVAILABLE：保留机械化状态查询和恢复入口。未宣称胜过人工、生成规格质量更高或实现已经通过验证 |
| sickn33/agentic-awesome-skills | ADDITIVE：完整离线技能正文、完整性绑定与技能栈组合，补充已有 README 链接索引 | 上游校验后的 2,689 技能完整目录；实际关键词检索、读取 3 个技能正文、组合不可变 stack；实际调用只读 MCP JSON-RPC handler；未安装或执行技能 | 有限范围 AVAILABLE：检索之后可读取和组合的独立能力。词法命中和结构校验不等于语义适用性判断 |
| HKUDS/nanobot | ADDITIVE：与模型调用分离的持久会话存储和分支 API | 未修改上游 SessionManager / JSONL store；保存 3 条公开合成消息，新 manager 从磁盘恢复；在第二个用户回合前分叉得到 2 条消息，清除分支的临时 goal metadata；删除分支后原会话仍在 | 有限范围 AVAILABLE：公开会话 bundle 的保存、恢复、分支和独立删除。未启用网关、模型、宿主客户端或常驻服务 |
| Bambiunivocal281/VecMem | ADDITIVE：希望获得本地两层记忆与检索 | 固定源码、真实 numpy 依赖下运行上游入口；实际 ImportError：memory_service 引用的 HnswSTM 不存在，文件实际定义 VolatileSTM；未改源码或提供替身实现 | UNKNOWN / CORE_PATH_UNTESTED；未激活。入口未能进入记忆工作流，不能据此宣称记忆没有价值 |

BATCH_TRIALS_EXECUTED = 4 个候选；8 次核心容器执行（OpenSpec 检查点与恢复 2 次、AAS 1 次、nanobot 4 次、VecMem 1 次）。nanobot 前 3 次属于裁剪准备漏掉动态导入，补齐同一提交的原始模块后成功，未改上游行为。

另有 3 个保留后的正式路由集成检查，以及 1 次 nanobot 制品清理复验；它们不计新增候选、采用或 USED。核心试验收据产生于 10 月 14 日夜间，路由检查跨过午夜，最终集成检查在 10 月 15 日上午完成；跨日时钟跨度不代表连续执行时长。

BATCH_AVAILABLE_ADDED = 3

BATCH_NOT_ADOPTED = 0 个明确无价值结论

BATCH_UNKNOWN = 1（VecMem）

USER_CAPABILITIES_AFTER = 7

INFRASTRUCTURE = 3（未增加）

AVAILABLE_TOTAL = 10（7 用户能力 + 3 基础设施）

USED = 3（新增 0；全部试验及调用检查都没有 downstream consumption）

METHODS = 2（BMAD_VERIFICATION_LOOP / EVIDENCE_CONDITIONED_SYNTHESIS，未改变）

LIMITED_SCOPE_ADOPTIONS = SPEC_CHANGE_RESUMPTION / VERIFIED_SKILL_CATALOG_COMPOSITION / DURABLE_AGENT_SESSION_BRANCHING

CORE_PATHS_STILL_UNTESTED = OpenSpec 的宿主 Agent 接入、实际长任务执行/恢复质量和代码正确性；AAS 的宿主 MCP 注册、cache 升级/apply、语义适用性和技能执行；nanobot 的实际客户端/模型共享网关、长期记忆及私密数据接入；VecMem 的实际记忆核心。TraceDecay / REA / mattpocock 未计入本批，未补造它们的新试验或采用记录。

ADOPTION_POLICY_STILL_SUSPECT = NO：本批已经贯通新增能力的真实功能验证、有限范围 AVAILABLE 和正式调用；这不证明它们已经成为最佳或常用方案，后续由真实使用和续新决定。

ACTUAL_NEW_CAPABILITIES = 规格变更恢复；校验后的离线技能检索/正文/栈组合；公开会话持久化、恢复与分支 API。

## 原始范围与新范围

旧 OpenSpec 微型任务和 AAS 三技能预览的 MARGINAL 原始收据保持不变。追加引用原收据摘要的范围说明，保留原执行时间并标记 execution_reused；这些说明不算新的执行。

新收据绑定 tested_capability / tested_path / capability_type / untested_paths。投影优先匹配同一 reviewed observation；同一仓库、同一 pin 的其他片段不再自动获得整个仓库的否定结论。未测试路径不会自动进入永久 WATCH。

Stage-B 和 Opportunity reviewer 已同步采用 ADDITIVE / REPLACEMENT 区分；新 Opportunity 记录可持久化这一分类，旧缓存保持兼容，未分类仍属 UNKNOWN。真实权限、固定来源、功能输出、源快照、独立 Human Gate、回滚和清理仍是激活条件。

## 可调用交付

沿用现有 ExecutionContract、隔离运行环境、activation queue、active pointer、Personal Capability Profile 和 consumer bindings。仅保留已验证的 slice，不把整仓库其他映射同时变成个人所有。

所有入口只接收本项目 `state/public-inputs/*.json` 中选定的公开/合成输入；候选运行无网络、无凭据、无宿主写入挂载。OpenSpec / AAS 复用锁定的 npm 构建；nanobot 的依赖轮子已固定摘要，复用现有 copy-only 制品组装，在离线容器中导入，未创建通用 Python dependency preparation shape，也没有全局安装。

三个能力均通过 `route_task → execute_task → invoke_scoped` 实际调用成功。功能检查前后画像相同。路由仍允许 MODEL_NATIVE / NO_RELEVANT_CAPABILITY；USED 仍需独立真实交付消费，且只投影到实际使用的 implementation slice。

旧 search-capabilities 只读取 legacy chancellor_decisions，遗漏只有新版评审/激活证据的能力。该只读入口现合并真实 scoped ownership，返回实际 activation、固定版本、用途和调用边界；不补造旧评审，也不执行候选。

能力详情页和读模型显示适用场景、已验证范围、未验证部分。实际页面已检查，未将试验输出计为真实项目使用。

## 固定来源与证据

| 候选 | 固定 source | 本地证据目录 |
|---|---|---|
| [OpenSpec](https://github.com/Fission-AI/OpenSpec/tree/9111a7654d7800391459431fff4eaf66e33a3d2e) | 9111a7654d7800391459431fff4eaf66e33a3d2e | state/bootstrap-20261014/OpenSpec |
| [AAS](https://github.com/sickn33/agentic-awesome-skills/tree/73188c9fefa671b805302e8e118531f7713a149c) | 73188c9fefa671b805302e8e118531f7713a149c | state/bootstrap-20261014/AAS |
| [nanobot](https://github.com/HKUDS/nanobot/tree/061b19afe18f986d86c5e9544980b13fd6fec001) | 061b19afe18f986d86c5e9544980b13fd6fec001 | state/bootstrap-20261014/nanobot-final |
| [VecMem](https://github.com/Bambiunivocal281/VecMem/tree/c050d293c872650f5a48300be435093974ae13ac) | c050d293c872650f5a48300be435093974ae13ac | state/bootstrap-20261014/VecMem |

staged.json / runtime.json / output.json / saved.json 保留合同、实际输出和收据摘要；activation.json 保留激活结果；invocation.json 保留正式路由检查。nanobot 的 saved.bound.json 是补齐缺失源快照绑定字段的追加收据，引用原收据并标记 execution_reused，不重写原记录、不增加执行次数。

旧试验、准备失败和源码错误均保留。当前 Opportunity / trial journal 解析错误为 0，试验容器与受控网络残留为 0。依赖和来源缓存、runtime state 按既有规则保留在 ignored 本地目录，不提交 Git。

## 验证、边界与提交

FULL_SUITE = 454 PASS / 110.816 s / exit 0。首次集成检查发现打包 defaults 未同步，修复后 focused 38 PASS；检索入口修复后 focused 21 PASS，最终完整检查通过。开发期另有 focused 52 PASS；仅新增 3 个关键行为测试，并扩展已有范围/读模型断言。没有候选排列组合或测试数量目标。

工程复杂度净增加：有限范围保留/调用、slice usage 绑定和三个功能入口；复用现有执行与状态存储。没有新增数据库表、sandbox engine、package manager、调度器、风险层级、自动采用状态机或 discovery source。

Scheduler 仅只读检查：Chancellor LastRun 仍为 2026-10-14 10:44:23 CST、结果 1；Radar 仍为 2026-10-13 20:30 CST、结果 1。未观察到新的自然成功链，历史失败保留，未手工触发或修改任务。

LOCAL_COMMIT = YES（本次本地提交；具体提交号见 Git HEAD）

WORKTREE = D:\personal-tech-intelligence

PUSH = NO / AUTO_PUSH = NO / NO RELEASE；v0.2.0 保持 e19578ce62a085fdcee66e76f352f951e217237c。

Secret 未读取；无付费 API；TradingAgents 未重跑；Codedown、Turndown、Archify、已有 METHOD 和 common runtime 保留。D:\money = NOT ACCESSED / NOT SCANNED / NOT MOUNTED。
