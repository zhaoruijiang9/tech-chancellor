# High-leverage capability acquisition — 2026-10-15

START_HEAD = `a6d86b573c0ace1ef6c8ff73f5c0feeaa689121b`；起始工作区干净。

本轮新增两个用户能力：**LOCAL_SPEECH_TRANSCRIPTION、PUBLIC_PAPER_RESEARCH**。都已完成真实 candidate execution、有限激活、能力检索和正式 route invocation。未重测或扩大上一轮四个基础计算能力，未制造真实任务或 USED。

## 能力账目与诊断分类

PROFILE_LINEAGE = `4 USER + 3 INFRA = 7` → 中间 Capability Bootstrap 增加 OpenSpec / AAS / nanobot → `7 USER + 3 INFRA = 10` → 上轮增加四项基础计算 → `11 USER + 3 INFRA = 14` → 本轮 `13 USER + 3 INFRA = 16`。

中间三项采用都来自提交 `5d9726a1db6c6afaf7fdff00a51fd7909281363b`，不是本轮补计，也没有重新评审。

| 能力 | 来源 | 实际 adoption receipt digest |
|---|---|---|
| SPEC_CHANGE_RESUMPTION | Fission-AI/OpenSpec，activation job 7 | 50ec21ae6176d9b6019ef6eb247a62b8cddaf1106f78cc0021d1cf395827ee52 |
| VERIFIED_SKILL_CATALOG_COMPOSITION | sickn33/agentic-awesome-skills，job 8 | 34a58c3a51d4636f35bec641ea1938a3f2321dc9304276cc1aec4ba77673eb65 |
| DURABLE_AGENT_SESSION_BRANCHING | HKUDS/nanobot，job 9 | d8309293bb6fb22e898e9b1bd6c908a629d3d43f965cc49053123a42492942e0 |

诊断口径仅用于本报告，没有新增 enum、ontology 或数据库字段：通用计算/文本变换原语记 FOUNDATIONAL；专用任务工作流记 DIFFERENTIATED。后者不意味着每一项都具有同等高杠杆。

| 账目 | Before | After |
|---|---:|---:|
| USER_CAPABILITIES | 11 | 13 |
| FOUNDATIONAL_CAPABILITIES | 6 | 6 |
| DIFFERENTIATED_CAPABILITIES | 5 | 7 |
| INFRASTRUCTURE | 3 | 3 |
| AVAILABLE 总计 | 14 | 16 |
| USED | 4 | 4 |
| ADOPTED METHOD | 2 | 2 |

FOUNDATIONAL 六项：Codedown、Turndown，以及 Directed Graph / Exact Algebra / Boolean Constraints / Geospatial 四项计算能力。原有 DIFFERENTIATED 五项为 Archify、Radar 技能发现、OpenSpec 恢复、AAS 目录组合、nanobot 会话分支。

## Scrybe：真正增加音频输入

SCRYBE_TRIAL = EXECUTED；SCRYBE_RESULT = **USEFUL**；SCRYBE_DECISION = **scoped AVAILABLE**，job 14。

固定 [Scrybe 0.2.1](https://github.com/coroboros/scrybe/releases/tag/0.2.1)，source `756d91963d9ce708c226212daa0b6d09f3e784af`。原始 Linux x86_64 release 压缩包 9,267,880 bytes；上游发布摘要已核验，解压二进制 33,305,744 bytes。原始 CLI 未修改。

SCRYBE_ARTIFACT_POLICY：64 MiB 是原有普通制品工程默认值，不是该已固定模型的权限边界。只对这个 repository ID + 固定 source，以及 `model/ggml-tiny.bin` 的**确切路径、77,691,713 bytes、SHA-256**开放一次候选专属 allowance；其他候选的单文件上限仍为 64 MiB，整个 tar 的 128 MiB 上限、解压路径/链接检查不变。

模型为原始 multilingual tiny，SHA-256 = `be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21`。下载上限就是该确切大小，超过 300 秒停止；release 下载另有确切 byte bound 和 240 秒界限。两大制品实际下载共 86,959,593 bytes，运行 tar 为 111,001,600 bytes；保留在 ignored 本地制品目录，无全局安装。运行沿用现有 Python 镜像和 copy-only 制品组装：1 CPU、1 GiB、120 秒、离线、非特权、宿主只读挂载，调用后销毁容器/派生镜像。

使用两段本机自制非敏感 TTS 音频，已知文本事先写定；没有录音、麦克风访问或用户私人音频。已验证交付接受公开 PCM16 / mono / 16kHz WAV 的 JSON envelope，音频最长 25 秒并同时受 1 MiB envelope 限制。该 envelope 只对固定 Scrybe slice 放宽，其他入口仍为 60,000 bytes。

| 样本 | 时长 | 最终交付调用推理时间 | 子进程峰值 RSS | 实际文本质量 |
|---|---:|---:|---:|---|
| 英文 / Microsoft Zira | 10.845 s | 3.256 s | 237,136 KiB | 24 词，规范大小写/标点后的 WER 0；3 个文本段，英文标点保留 |
| 普通话 / Microsoft Huihui | 13.165 s | 3.270 s | 237,760 KiB | 4 段，输出繁体；“试验”误作“事业”，没有擅自修正输出；中文标点未恢复 |

中文原始简体参考 CER = **26.09%**，未达到最初简体逐字 25% 数值门槛。使用独立写定、语义等价的繁体参考后，CER = **4.35%（2/46 字）**。两项都保留；不是把繁简差异和真实误识混为一谈，也不宣称通过简体逐字准确要求。最终仅采用**需校对的短音频草稿/分段文本**范围。

原始 Scrybe 普通话逐词导出还出现两个 replacement characters，英文逐词时间存在零长度项。正式 adapter 只交付原始 segment text/start/end，明确省略未合格的 words 数据；没有修改 ASR 核心、纠正识别文本或把错误结果包装成精确转录。原始两次输出保留，分段交付适配后实际重新执行两种语言，结果一致。分段时间可用于定位，未证明精准对齐。

不涵盖噪声/口音/多人重叠、长录音、翻译、diarization、其他语言或所有输入格式。模型大小与原始 CLI 是本轮固定范围，不代表“Scrybe 全能力”。

## PaperLens：公共研究资料包

PAPERLENS_PUBLIC_PATH = **OpenAlex + Crossref + arXiv 公共 metadata、原始 dedup/version matcher、原始 citation route**。没有启动服务或完整 AppState/AI，没有加载本机用户配置、认证数据库、大学代理、浏览器会话或私有文献库。

PAPERLENS_TRIAL = EXECUTED；PAPERLENS_RESULT = **USEFUL for research material collection**；PAPERLENS_DECISION = **scoped AVAILABLE**，job 15。没有采用自动研究结论或整套 PaperLens。

固定 source `736af5af98c659153182ceefa5aee46e166055cb`。16 个纯 Python 依赖固定版本与下载 digest，采用原始包源码和原始 distribution metadata；不构建通用 Python dependency manager。首次实际调用暴露漏打包 Werkzeug metadata 的准备问题，补齐原始 metadata 后继续；该环境/组装失败不判候选价值差。

代表性研究问题：LLM agent 的长期记忆工作覆盖什么机制，哪些是重复/预印本发表版本，哪些引用关系可追溯。两条一般性 query，不使用独立论文标题把任务降为单个 API 命中。

最终两条 query × 三来源，9 次真实匿名 GET 全部 HTTP 200；用时 20.619 秒：

- 取得 37 条原始记录，合并为 34 条；原始对象未变。
- 1 个跨来源合并记录，4 条版本关联建议；26/34 条具备 title/author/year，其余不补造 metadata。
- 原始 citation route 对实际返回的 Frontiers 论文取得 7 条 citing 和 27 条 referenced 记录。
- 两条具体身份通过独立 Crossref 解析核对，另检查 [ACL 原始论文页面](https://aclanthology.org/2026.acl-long.981/)和 [Frontiers 原始论文](https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2025.1591618/full)。这不代表全库 metadata 正确。

实际运行发现上游 `routes/graph.py` 用逗号拼接 OpenAlex ID，导致 references 查询 HTTP 400。已保存真实错误响应；按[官方 OR 语法](https://help.openalex.org/api/filter)独立复现 `400 → 200 / 27 results`，只把该行 join 从 `,` 改成 `|`。不改 ranking、匹配、来源或研究逻辑。运行的是**固定上游 + 披露的一行本地兼容修复**，不是 pristine upstream；patch、摘要和实际源码快照随收据保留。原始失败、未修复结果和修复后结果均保留。

### 公平 baseline 与局限

普通 web/search 实际找到并读取了 [MemGPT](https://arxiv.org/abs/2310.08560)、[Generative Agents](https://arxiv.org/abs/2304.03442)、[MemoryBank](https://ojs.aaai.org/index.php/AAAI/article/view/29946)、[LongMem](https://arxiv.org/abs/2306.07174)等原始页面，能够区分 context paging、经验/反思记忆、遗忘更新、可训练检索侧网络，并手工辨认 MemoryBank 的预印本/发表版。没有把 baseline 做弱。

普通模型结合 web 在问题解释和相关性判断上更好。PaperLens 的增量是一次可复用、机器可读的多源搜集/来源保留/合并建议/引用邻域输出，而不是更好的科学综合。它仍会返回不相关结果；OpenAlex 的 title AND abstract 过滤使第二条 query 为零结果；同题多个表示仍然残留，version suggestions 不能当 canonical 合并，也不能把每条结果当独立研究。原始身份全部保留供核查；这是 adopted slice 的明确边界，不掩饰为已解决。

权限按本次公共无凭据路径判断，未因仓库存在认证功能而升级。复用已注册 managed Python 和现有 public CONNECT proxy，不增加 scheduler、网络引擎或服务。实际 Python 路径核验：public HTTPS 可达、private destination 拒绝、direct egress 拒绝、credential absent。adapter 另限制三个来源 host、GET、无 credential/cookie、每次 ≤18 requests / 10MB response、约 95 秒请求窗口、120 秒 runtime。代理底层只保证 public IPv4:443，不声称其自身做 domain allowlist 或 TLS inspection。

PaperLens **Community License** 允许本次个人/学术/教育/研究非商用，副本保留许可证；商业集成、营收活动、付费服务须上游事先书面授权。没有把它描述为不受限的 MIT 工具。

## 真实使用、后台和工程成本

NEW_USER_CAPABILITIES = 2；NEW_FOUNDATIONAL_CAPABILITIES = 0；NEW_DIFFERENTIATED_CAPABILITIES = 2；NEW_USED = **0**。AAS 既有 USED 保留。两项代表性试验和正式路由调用目的都为 TRIAL；调用前后真实 usage 画像一致，无 downstream consumption 造数。

OTHER_CANDIDATES_PROCESSED = **0**。本批以两条完整的高杠杆获取链自然结束，没有为数量再包装基础库或点名搜新候选。已有 backlog 未被清空、重排成假成功或强制采用。

ACTUAL_CAPABILITY_SURFACE_GAIN：新增本地音频→可校对文本的输入类型，以及凭据全空的多来源论文研究资料包。MAIN_REMAINING_GAPS：真实噪声/长音频与更多媒体输入；文献相关性和可靠版本归并；深度逆向/软件操作与真实工作消费。下一步应让真实任务选择并检验这些入口；继续扩面时优先新输入/新研究边界。

NATURAL_BACKGROUND_STATUS：只读 Task Scheduler，没有新于 2026-10-14 的 Chancellor 事件。最新原链仍为 114 → 129 → 100 → 200 → 201 → 102，action result `2147942401 / 0x80070001`；LastTaskResult 1，不能报自然 PASS。Radar LastRun 仍为 2026-10-13 20:30、result 1。两任务 Ready，StartWhenAvailable=true，下一计划分别为 2026-10-16 03:30 / 20:30 CST。未修改设置、手动 Run Task、改变触发时间或用 wrapper 成功替代自然证据；这些既有记录未证明本轮整个 discovery/acquisition 持续停摆，未切换主线修 scheduler。

工程只扩展真实候选阻断：一项 exact model allowance、同源 Scrybe 输入 envelope、已注册 Python 的现有公共代理调用，以及两个真实制品复用所需的 copy-only helper。nanobot 仍保持原 32 MiB artifact 条件；其他候选没有得到 Scrybe 的 allowance。没有通用模型/媒体/research 平台、新数据库、ontology、scheduler、evaluator 或自动 adoption 状态机。

两项最小回归保护候选专属 size/hash allowance 不能变成全局放宽，以及未注册 Python 镜像不能进入公共网络 profile。focused 37 PASS；原有真实 containment qualification 13 checks PASS；新增 Python 实际网络边界检查 PASS。FULL_SUITE = **458 PASS / 210.896 s / exit 0**，本轮仅运行一次完整 suite。

证据根：`state/high-leverage-20261015/`。Scrybe 原始输出和错误在 `Scrybe/`，最终分段交付/收据/激活/路由在 `Scrybe/segment-delivery/`；PaperLens 环境失败、未修复结果和最终 `PaperLens/citation-repair/` 分别保留。`profile.diagnostic.json` 保存 lineage，`profile.final.json` 和 `dashboard.final.json` 为当前投影；`scheduler.json` 是只读 OS 证据。来源/模型/依赖和运行证据不提交 Git；原始 journal 不覆盖。

LOCAL_COMMIT = YES；WORKTREE = `D:\personal-tech-intelligence`；PUSH = NO；AUTO_PUSH = NO；NO RELEASE。`v0.2.0` 保持 `e19578ce62a085fdcee66e76f352f951e217237c`。

无付费 API；真实 secret 未读取、输出、复制或 hash。`D:\money = NOT ACCESSED / NOT SCANNED / NOT MOUNTED`。
