# 技术丞相 · TechChancellor

**在自己电脑上找工具、看试用结果、留住好用的做法。**

比如你想核对论文引文，直接搜“引文”。点开项目，可以看到它能帮什么忙、试过没有、现在能不能用。项目原名、版本和技术细节留在展开区。

[英文版](README.md) · [使用文档](docs/USAGE.md) · [产品设计](docs/design/TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE.md)

![技术丞相首次打开时的首页](docs/images/control-center.jpg)

## 怎么看结果

- **已验证工具**在特定任务里试过。点开能复制示例用法。“实际用过”表示已经用于真实任务。需要隔离环境的工具会在环境未启动时单独提示。
- **已用的做法**有实际任务记录。可以只采用其中的思路，原项目无需因此安装。
- **值得试试**说明有潜在用途。先看适合什么任务、还缺什么条件，再考虑要不要试。
- **待处理**里只有“等你选择”需要你拿主意。选择“继续评估”只会记录意见。权限受限的项目在这里不能授权。
- **暂时搁置**包含用不上、只作参考、缺少证据和试过但效果不明显的项目，可以按原因筛选。列表默认只看标题，点“展开说明”能一起看各项目保留或搁置的原因。

**最近想做什么，工具箱能跟上吗？** 在本机启用[近期关注](docs/RECENT_NEEDS.md)后，首页会显示从最近对话里整理出的任务。点开任一方向看相关项目，也可以选择“不再关注”。它会影响下次优先找什么、先评审什么，不会批准安装或试用。

首页能切换近三天和全部时间。点数字可以看项目清单，再按首次评审、复查、软件试用情况或原因筛选。

**看过这么多项目，怎么没新增工具？** 如果近三天的“已验证”为零，点这个数字，能看到哪些项目只适合借鉴思路，哪些还缺条件。点下方的累计试用数，直接看试完的项目、实际效果和采用情况。如果自动试用卡在准备环境这一步，点“查看原因”能看到最近的记录。评审只看资料，不能据此判定软件好不好用。

“动态”里的“版本变化”说明更新会影响哪些用法。核对说明不会自动升级。运行环境刚启动时，点“状态”里的“重新检查”可以马上复查。

同一项目评过多次只算一个，分类按当前结果显示。没有试用记录的项目不能算作试用失败。
工具箱按能做的事计数，还包括单独验证的工具。同一个项目也可能提供多种用途，两个总数可能不同。

按 `Ctrl + K` 在本机搜索，按 `/` 在当前列表查找。可以直接写“截图翻译”“把录音变成文字”，也可以输入项目原名。完整名称优先匹配。按用途找时，会优先列出标题相关的已验证工具和用过的做法。打开详情再返回，会回到之前的位置。
界面用中文简述用途。确认来源、查看原始评审或检查技术记录时，点开详情下方的说明。

## 当前进展

开发分支已在 v0.2.0 之后继续更新。已发布版本和标签保持不变，V1 尚未发布。

系统会从公开项目、研究资料、技能目录和官方发布中寻找新选择，逐项比较用途、成本、权限和已有工具。
具体覆盖范围取决于本机配置。已有工具能解决的问题，只有试出明确改善才值得换。
对以前做不到的事，可以先用一个有代表性的例子验证。发现新版时，会单独检查它是否改变原来的判断。
[后台任务](docs/AUTONOMOUS_INTELLIGENCE.md)和[版本跟踪](docs/CAPABILITY_RENEWAL.md)都有适用范围，目前不会自动替换或淘汰现有工具。

Codex 或本地工作流可以根据任务选用自身功能、已验证的工具或已经采用的做法。
[如何为任务选择工具](docs/CAPABILITY_ROUTING.md)说明了怎样记录真实使用。
第一阶段还需要一次合适的真实任务，用上通过这个入口调用的外部工具结果。仅运行成功仍不足以证明它帮到了用户。
[设计评审](TECHCHANCELLOR_PRODUCT_RESET_AND_V1_ARCHITECTURE_REVIEW.md)和[路线图](docs/design/TECHCHANCELLOR_V1_PRODUCT_ARCHITECTURE.md)列出了后续目标与验收条件。

## 维护与更新

到“状态”页查看最近一次查找、评审和检查新版的结果。到“动态”页查看具体变化。
[本机工具、Codex 版本和官方技能目录检查](docs/USAGE.md#local-capability-maintenance)默认关闭。
在本地 `config/local_inventory.json` 中将 `enabled` 和 `official_skill_catalog` 设为 `true` 后，
运行 `python run.py official-skill-catalog` 获取官方目录。以后可用
`python run.py official-skill-catalog --cached --query cli` 离线搜索。查询不会安装技能。
[评审交接](docs/REVIEW_HANDOFF.md)优先读取已有答复，等待中的请求会保留。

## 五分钟开始（Windows）

需要 Python 3.11+ 和 Git。启动基础页面只需要 Python 标准库，无需登录 GitHub、安装 Codex 或启用计划任务。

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

在同一目录打开另一个终端。以下命令依次查找公开项目、整理资料和查看已有工具。

```powershell
.venv\Scripts\python.exe run.py scan --config config/discovery.quickstart.json
.venv\Scripts\python.exe run.py build-library
.venv\Scripts\python.exe run.py my-capabilities
```

匿名查询可能遇到网站的次数限制。未完成的检查会单独说明，已保存的内容仍然可以看。查找过程不会调用 Codex、安装项目或运行第三方代码。

## 真实案例

技术丞相曾检查 [awesome-claude-skills](https://github.com/ComposioHQ/awesome-claude-skills) 的只读目录，核对了具体版本，测试查询功能并演练了回退。后来一次真实查找用到了这个目录，并找到了 [context-engineering-kit](https://github.com/NeoLabHQ/context-engineering-kit)。

进一步读完项目说明后，发现它和现有做法重叠较多，缺少实际改善的证据。最终只保留资料，没有安装或运行该项目。新安装的工具箱不会继承这个案例。

## 安全边界

自动试用只覆盖已有测试办法、风险低、范围明确而且可以回退的任务。
v0.2.0 不会自动运行任意第三方代码。开发版增加了可选的[隔离试用环境](docs/SECURE_EXECUTION.md)，只支持通过本机隔离验证、指定版本且有明确执行计划的任务。
涉及凭据、服务权限、金融账户或受保护项目时，仍需遵守各自的授权要求。

数据库、个人选择、安装版本、当前使用的版本、运行记录、缓存和个人报告留在本机。通用配置文件里列出的工具需要在本机单独验证。

## 可选配置

- **隔离试用**可使用 Docker Desktop 和 WSL2，只支持经评审的有限任务。新安装默认未配置。详见[适用范围和限制](docs/SECURE_EXECUTION.md)。
- **只检查环境**可运行 `python run.py trial-check`。结果分别列出引擎、三个本机镜像和是否已暂停试用。检查不会下载或运行项目。参见[暂停试用和排查环境](docs/SECURE_EXECUTION.md#trial-controls)。
- **自动评审**可以使用 Codex CLI。模型优先读取环境变量，其次是本地配置，最后使用命令行工具的默认设置。也可使用[评审交接](docs/REVIEW_HANDOFF.md)。[技能模板](integrations/codex/personal-tech-intelligence/SKILL.md)需要先调整本机路径，初始化不会全局安装。
- **GitHub 登录**可以提高公开查询次数。通过进程环境变量提供访问令牌，避免写进仓库。
- **Windows 计划任务**需要单独启用，可以撤销。初始化不会创建。
- **阅读文档**可以直接用“文档”页，也可以用 Obsidian。

[详细配置、调度、维护命令和升级](docs/USAGE.md)

## 从 v0.1.0 升级

先停止本机后台运行，将 `state/`、本地配置和安装目录备份到项目目录以外。旧版本曾把部分个人文件纳入版本管理，更新代码可能移除这些文件。备份后更新代码并运行 `python run.py init`。这一步可以重复执行，会保留有效历史记录，无需删除数据库。

## 反馈与交流

欢迎告诉我们哪些推荐有用、哪些让你分心、哪些地方难懂，以及安装和试用时遇到的问题。

- [Bug / 功能建议：GitHub Issues](https://github.com/zhaoruijiang9/tech-chancellor/issues)
- [公开讨论：GitHub Discussions](https://github.com/zhaoruijiang9/tech-chancellor/discussions)
- 私下联系：**2565455406@qq.com**

## 许可协议

当前开发版采用 [MIT + NO CLAUDE（MITNC-1.0）](LICENSE)，源码可见。
第 2 条将 Anthropic, PBC 及条款中定义的相关方排除在授权范围外。
独立用户使用工具的条件见第 2(c) 条。
[v0.2.0](https://github.com/zhaoruijiang9/tech-chancellor/blob/v0.2.0/LICENSE) 及更早发布版本保留原许可。

这是早期开发者工具，不声称企业级完备或盈利能力。[更新记录](CHANGELOG.md) · [贡献说明](CONTRIBUTING.md) · [文档索引](docs/README.md)
