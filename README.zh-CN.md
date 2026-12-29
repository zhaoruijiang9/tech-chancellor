# 技术丞相 · TechChancellor

**一个 local-first 的个人技术能力进化系统。**

技术丞相持续把外部技术变化转化为可调用的新能力与更好的工作方式，
再通过真实任务结果更新个人能力组合。它希望减少寻找、准备和维护有用技术的人工工作，
也发现用户尚未意识到的新可能。

[English](README.md) · [使用文档](docs/USAGE.md) · [V1 产品设计](docs/design/TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE.md)

## 当前开发状态

当前开发分支包含大量 **v0.2.0 发布之后的开发提交**。
已有 release 和 tag 保持不动；当前没有发布 V1。

- 已实现：有界发现和评审、受支持的低风险准备与试用、有限范围激活、能力与使用证据，以及建议式续新。
- **Host Bridge 已就绪**：Codex／本地工作流可通过显式入口，选择原生处理、已有 delivery、
  已采用方法或组合，并关联真实下游交付与使用结果。见[宿主消费契约](docs/CAPABILITY_ROUTING.md)。
- **V1 Stage 1 = PENDING_REAL_EXTERNAL_USE**：原生任务交付与桥接契约已经验证，
  仍需一个自然适合现有 external delivery 的真实任务完成消费。
  执行成功不等于消费，消费不等于有帮助，有帮助也不等于 preferred。
- Autonomous growth 已在受支持路径实现；尚不能据此声称稳定无人值守、广泛自动获取，
  或所有 AVAILABLE 能力都在高频、有效地使用。

当前批准的设计基线是 [Product Reset / Architecture Review](TECHCHANCELLOR_PRODUCT_RESET_AND_V1_ARCHITECTURE_REVIEW.md)
和 [TechChancellor V1 Product Architecture](docs/design/TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE.md)。
两份文档保留当时的设计状态与代码定位，用于解释设计方向和验收条件，不代表 V1 已经完成。

![技术丞相控制中心：独立空白安装](docs/images/control-center.jpg)

## 核心闭环

**观察变化 → 理解 → 比较 → 获取与验证 → 激活 → 使用 → 续新**

主动演进与真实任务消费并行：一条发现新能力和新版本，一条让已有路线参与用户工作。
当前 Gap、任务和 GitHub 热度都不是探索的前置条件。
现有来源覆盖仓库信号，以及有界的技能、研究、方法和官方发布观察；具体覆盖取决于已配置适配器。

[主动技术情报](docs/PROACTIVE_INTELLIGENCE.md)比较新变化能提供什么、已有路线、成本与真实权限。
新增一种有用工作方式，可以通过一次有代表性的有界试验有限保留；替代已有路线则需要范围明确的改善证据。
AVAILABLE 表示可用范围，不直接证明日常收益。

真实任务进入时，宿主提供目标、选定输入和当前授权。
适合已有 delivery 时复用受控执行器；原生处理更合适时保留原生路线。
结果实际进入后续交付，才形成消费记录。
[能力续新](docs/CAPABILITY_RENEWAL.md)继续比较当前实现与挑战者；自动替换和淘汰仍未开放。

[后台循环](docs/AUTONOMOUS_INTELLIGENCE.md)复用现有发现、评审和受支持的获取路径，
在有界范围内工作，低价值观察可以安静结束。
[V1 路线图](docs/design/TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE.md#j-实施阶段迁移优先级与停止条件)
不会让首次真实消费验收阻塞正常主动发现。

**来源不等于实现，实现不等于能力。** 一个仓库可以提供多项能力，多种实现也可以提供相同能力。收藏项目不是“拥有能力”的证明。

## 维护与更新

在控制中心的“系统状态”页查看调度、待评审材料和组件状态。
[本机盘点、Codex 版本和官方技能目录](docs/USAGE.md#local-capability-maintenance)默认关闭。
在本地 `config/local_inventory.json` 中将 `enabled` 和 `official_skill_catalog` 设为 `true` 后，
运行 `python run.py official-skill-catalog` 获取官方目录。以后可用
`python run.py official-skill-catalog --cached --query cli` 离线搜索。查询不会安装技能。
[宿主评审](docs/REVIEW_HANDOFF.md)优先导入已有答复，等待中的请求保留在队列中。

## 五分钟开始（Windows）

需要 Python 3.11+ 和 Git。运行依赖仅为 Python 标准库；Codex、GitHub 登录和计划任务不是基础启动要求。

```powershell
git clone https://github.com/zhaoruijiang9/tech-chancellor.git
cd tech-chancellor
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py init
.venv\Scripts\python.exe run.py health
.venv\Scripts\python.exe run.py dashboard --browser
```

也可双击 `打开技术丞相.cmd`，默认打开桌面式本地窗口。`init` 可重复执行，不覆盖已有本地选择，不安装能力或计划任务。新用户从空个人状态开始，不继承作者的评审、能力或授权记录。

在另一终端开始一次有界、只读的公开发现：

```powershell
.venv\Scripts\python.exe run.py scan --config config/discovery.quickstart.json
.venv\Scripts\python.exe run.py build-library
.venv\Scripts\python.exe run.py my-capabilities
```

匿名 API 可能限流，系统会明确报告降级；基础页面仍可用。这一步不会调用 Codex、安装项目或执行第三方代码。

## 真实案例

[awesome-claude-skills](https://github.com/ComposioHQ/awesome-claude-skills) 的只读索引经过版本固定、检疫、静态审查、回滚演练、功能测试和评估，成为可用的 Skill 生态发现能力。随后 Radar 的真实生产调用提供了 USED 证据。

它发现 [context-engineering-kit](https://github.com/NeoLabHQ/context-engineering-kit)，经有界 README 取证、统一候选准入，进入正式 Chancellor。实际最终判断是 **REFERENCE_ONLY（仅作参考）**：重叠较高，暂无已证明的增量收益，因此没有安装、没有执行。

技术丞相不仅判断“装什么”，也判断“不值得装什么”。案例不会作为个人状态注入新用户安装。

## 安全边界

**SAFE_BY_CONTAINMENT**：自动路径只允许低风险、有界、可回滚、已有安全适配器支持的行为。初步语义筛选不是最终 Chancellor 决策。

已发布的 v0.2.0 **不会自动执行任意第三方 Python、Node、CLI 或 MCP 服务**。发布后开发增加了可选的 [Docker/WSL2 有界执行底座](docs/SECURE_EXECUTION.md)，需要本机真实隔离验证和明确的固定版本执行计划，并非任意项目执行授权；凭据、服务、权限、金融账户及受保护项目仍保留人工边界。

数据库、用户批准、安装版本、active pointer、使用回执、缓存和个人报告仅保留本地。`CONFIG != STATE`：通用说明不代表任何人已经拥有或批准采用该能力。

## 可选配置

- 安全执行：可选 Docker Desktop / WSL2 Linux 底座，仅支持经评审的离线、有界任务。新安装默认未配置，必须完成本机真实隔离验证；基础产品不要求安装 Docker。详见[边界和限制](docs/SECURE_EXECUTION.md)。
- Codex CLI：正式 Stage B 和上游语义复审需要它；基础页面不需要。模型优先级为环境变量 → 本地忽略配置 → CLI 默认，不绑定作者的模型名。可选[宿主技能模板](integrations/codex/personal-tech-intelligence/SKILL.md)使用前需调整本地 PTI 路径；初始化不会全局安装技能。
- GitHub 认证：可用进程环境变量提高公开 API 额度，不要把 token 写入仓库。
- Windows 计划任务：明确、可撤销的可选部署，初始化不会创建。
- Obsidian：可选 Markdown 阅读器，控制中心自身也能阅读文档。

[详细配置、调度、维护命令和升级](docs/USAGE.md)

## 从 v0.1.0 升级

先停止自己的后台运行，将 `state/`、本地配置和安装目录备份到 checkout 外，再更新代码并运行 `python run.py init`。迁移是幂等的，保留有效历史记录，不需要删除数据库。Git 更新可能移除旧版本曾跟踪的个人文件，升级前的外部备份不可省略。

## 反馈与交流

欢迎反馈有用或噪声推荐、能力方向、安装体验以及过于保守或激进的激活边界。

- [Bug / 功能建议：GitHub Issues](https://github.com/zhaoruijiang9/tech-chancellor/issues)
- [公开讨论：GitHub Discussions](https://github.com/zhaoruijiang9/tech-chancellor/discussions)
- 私下联系：**2565455406@qq.com**

## 许可协议

当前开发版采用 [MIT + NO CLAUDE（MITNC-1.0）](LICENSE)，源码可见。
第 2 条将 Anthropic, PBC 及条款中定义的相关方排除在授权范围外。
独立用户使用工具的条件见第 2(c) 条。
[v0.2.0](https://github.com/zhaoruijiang9/tech-chancellor/blob/v0.2.0/LICENSE) 及更早发布版本保留原许可。

这是早期开发者工具，不声称企业级完备或盈利能力。[更新记录](CHANGELOG.md) · [贡献说明](CONTRIBUTING.md) · [文档索引](docs/README.md)
