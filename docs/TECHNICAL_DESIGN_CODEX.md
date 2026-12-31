# 本机 Wrapped 增强版技术方案

> **第三阶段已实现并验证。** 下文保留第一阶段设计与待复核假设，便于追溯。最终接口、来源证据等级、启用条件和限制以[本地使用说明](../skills/wrapped/reference.md)及[逐项实现复核记录](IMPLEMENTATION_REVIEW.md)为准。主要变更包括技能与命令行双入口、分组复用月摘要、静态 SQLite 显式授权、镜像歧义隔离、导出范围校验及离线页面验证。

## 原始设计记录

版本为设计稿 1，供独立只读复核。项目根为 `.`。文中除 `docs/`、`tests/` 外，代码路径均相对 `skills/wrapped/`。命令、配置扩展、样本和验收值均为下一阶段的实现约定。本轮只静态核对项目副本，未运行程序，未查阅个人数据、产品安装目录、远端资料或真实导出包。

## 一、交付边界与现状

一次 `/wrapped` 应产生一份能离线打开的本地报告。每个数字可以追到统计口径，每段推断可看到依据。无资料时仍交付覆盖说明，不能生成示例人生。保留两条现有 Python 命令，增设一个调用同一批函数的本机入口，确保在没有对话模型、连接器、网络和标准输入的环境里也能从头走完。

### 代码核对记录

| 项目内证据 | 现状和直接影响 |
|---|---|
| `SKILL.md` 第 13–52、54–88 行，`agents/openai.yaml` 第 4 行，`eval.md` 的 Build 和 Plan quality | 技能层决定周期和叙述，首跑问三项、缺计划重问、结束可能提清理或月度任务。配置写入和这些动作写在指令里，删 Python 提示不足以改变流程。 |
| `reference.md` 的 Commands、Settings file、From sessions.py to cards | 定义命令、配置示例和卡片映射。副本内没有真实 `config.md`、会话、快照、第三方导出或测试库。`agents/openai.yaml` 是入口元数据。 |
| `scripts/sessions.py` 第 44–54、119–136、306–346、393–527、529–886 行 | 路径在模块加载时绑定，只有四个原生日志读取器。`settings()` 仅解析时区、排除目录、未勾选的日志和 Git。`Reader.prompt` 遇同会话同一时刻会合并不同消息，部分辅助统计早于最终排除。不能直接在后面追加更多工具计数。 |
| 同文件第 919–1201、1215–1344、1449–1593 行 | 主题按大对话和小对话样本加权。月快照当前写 v3，兼读混合旧格式，`clean_snaps` 会改写旧文件。`--detect` 早于主过滤逻辑，部分日期来自文件名或 mtime。无参 CLI 取本月。`--count` 在写快照之前返回。 |
| `scripts/build.py` 第 15–32、108–115、128–244、246–292 行 | 入口只消费卡片 JSON。月份文件名依赖 `%B %Y`，未知字段仅警告却可能进入整页和历史。当前先存历史再生成 HTML，替换 `wrap-data`、转义标题及 `<`，并可能复制 `thumb.png`。 |
| `assets/template.html` 第 13–15、329–479、481–866、938–1149、1157–1239、1309–1411 行，`assets/thumb.png` | 有外部字体、示例弹窗、内嵌 recipe、示例数据和复制提示词。末卡还有问句。卡片是条件生成的，计划可能少于四张。`loves` 直接声称用户说过，分享图和计划文档也各自格式化。缩略图是本地静态 PNG。 |

旧稿 `docs/TECHNICAL_DESIGN.md` 只提供候选线索。特别是 `transcript_full.jsonl`、`agy-sessions`、若干 IDE 数据库路径和键名不在原脚本中。不能把它们标注为已在本机验证。对照两份设计时，以实际可测试的输入契约、失败行为及下列证据标记为准。

## 二、从触发到交付

### 2.1 入口与执行顺序

表内命令以项目内的 `skills/wrapped/` 为工作目录。实际技能按自身文件定位脚本，避免误用全局同名技能。实现与测试阶段只用隔离环境，正式生成个人报告另按用户授权的运行范围执行。

| 操作 | 约定 |
|---|---|
| `/wrapped` 或 `$wrapped` | 调用项目副本 `python3 scripts/run.py`。已有明确周期、时区和排除项则转成参数，其他值走默认。静默完成，禁止欢迎问答、收集目标或精力的追问、草稿确认及结尾追问。 |
| `/wrapped settings` | 只显示脱敏后的有效设置和来源状态，可用 `run.py --settings` 实现。不启动问卷、不自动写配置。用户单独明确要求改设置才另行按指令处理。 |
| `python3 scripts/sessions.py` | 保留无参本月至今及 `--period`、`--detect`、`--timezone`、`--skip-tools`、`--skip-projects`、`--git`、`--no-save`、`--count` 可重复、`--messages`、`--from`、`--chats`、`--themes`。新增 `--period auto`、`--imports-dir DIR`、`--live-only`。正常 stdout 为一个 JSON。 |
| `python3 scripts/build.py DATA` | 保留 `--check`、`--sample`、`--out`、`--no-save`、`--open`。`--check` 只校验，不落盘、不打开。`--sample` 独立生成 `wrapped-example.html`，永不用于个人回退。 |
| `python3 scripts/run.py --period 2026-12 --timezone Asia/Shanghai --imports-dir DIR --no-save --out PAGE.html` | 新入口支持同名筛选参数、`--live-only`、`--git`、`--open`。默认 `--period auto`。返回一份小 JSON，包含 `status, period_key, output, opened, history_saved, plan_cards, coverage, warnings`。只向调用者交付报告路径和必要限制。 |

1. 一次性读取有效设置和时钟，生成不可变的运行上下文。先合并禁用项，再枚举已启用根。无配置时使用内存默认值，缺文件不当成授权扩展，首跑和重跑走同一条路径。下次可发现新放入的规范导出。无自动初始化、覆盖配置或修改已有目录权限。
2. `--detect` 是独立、只读的诊断命令，沿用统一探测器。`run.py` 在收集过程中生成同样的诊断，避免先读遍日志再读取一次。按清单限量读，按文件恢复，去重、过滤、统计后才选取卡片证据。默认不生成 `messages.txt` 或 `chats.tsv`，也不把它们交给外部模型。
3. 从本周期计数、合规的既往计划和明确自述形成卡片 JSON。执行与 `build.py --check` 相同的检查。可选卡片不合规时去掉该卡重检一次，核心字段不合规时停止发布并保留旧文件。渲染、回读校验和发布只进行一次。
4. 默认页面 `~/wrapped/wrapped-<YYYY|YYYY-MM>.html`，历史 `STATE/history/<同周期>.json`。`STATE` 为 `XDG_CONFIG_HOME/wrapped`，未指定时为 `~/.config/wrapped`。保存规则见第七节。`--no-save` 对统计禁止写快照，对构建禁止写历史，对新入口两者都禁止，仍交付指定 HTML。`--live-only` 同时禁止消费旧快照和旧计划。`--from`、`--themes`、`--detect` 不写状态。
5. 有可用且已获授权的本地查看器时，技能可以传 `--open`，只打开生成并校验过的本地 HTML。无查看器或打开失败直接交付链接。仅在确认启动成功时说“已打开”。交付示例为“[本月回顾](本地文件链接) 已生成，含两张下月建议卡。部分记录缺少时间，未计入本月。” 分享功能可用时补充一句本地复制说明。无计划不承诺末四张卡。全程不读 stdin，不改 `cleanupPeriodDays`、`sessionRetention`，不注册、建议或执行定时任务，不发消息或上传文件。
6. 只清理由本次运行创建的私有临时文件，放在 `finally`。绝不清理应用历史、用户导入、原始证据或既有计划。用户显式指定的输出文件按输出处理。

退出码约定为 `0` 已完成，含 `ok / partial / empty`，`1` 为核心校验或写入失败，`2` 为参数或关键设置非法。单个来源无权限或不识别只影响覆盖。所有来源失败时交付“未取得可统计记录”的诊断页，标 `partial`，与确认本期未读到有效输入的 `empty` 分开。已有正常同周期报告时，诊断页使用独立的 `wrapped-<period>-coverage.html`，不覆盖历史和正常页。显式 `--out` 则按指定文件交付，禁止目标与输入重合。

### 2.2 周期、时区和明确的缺省值

- 指定 `YYYY`、`YYYY-MM` 优先。`month/mtd/本月`、`year/ytd/今年` 取当前周期，`去年/上月` 后退一周期。中英文单独月份名取最近已开始的该月。`auto` 先判断 12 月为今年至今、1 月为去年全年，再判断其他月 1–7 日为上月，其余为本月至今。例，上海 2026-12-31 触发技能取 2026，直接无参运行 `sessions.py` 取 2026-12。计划周期始终是所选周期的下一个自然月或年。已过去的计划期不补写当时的意图或事后里程碑。
- 时区依次取 `--timezone`、配置 `Time zone`、系统可解析的 IANA 时区、系统本地规则。优先 `zoneinfo.ZoneInfo`，支持 UTC。错误的显式时区报参数错误。系统缺时区数据库时，无法兑现显式名称则给出清楚诊断，不暗用另一时区并保留原标签。未指定且只能使用本机规则时按每个瞬间转换，标 `system-local`，不跨运行复用无法比对的时区快照。不得从聊天内容、IP、账号或日历猜所在地。
- 固定一次 `now_utc`。用所选时区构造日历起点和下一周期起点，再转 UTC 比较，区间 `[start_utc, min(next_utc, now_utc))`。通过实际时区规则求边界，非固定 24 小时累加。无效月份、无法构造下一期的年及纯未来周期在读取来源前拒绝。当期恰在首个瞬间允许空区间，`days_in_period=0`。旧 `period.end` 保留最后包含的本地日期，空区间置空，另给 `end_exclusive` 和 `as_of`。`to_date` 映射到 `toDate`，未结束的卡片、分享图标“截至……”。
- 复用 `STATE/config.md` 的 `Name, Scope, Skip folders, People, Time zone, ## Sources`。缺省 `Name=You`，不查用户名、Git 姓名或账户。`Scope=work and personal`，`People=none`，无排除目录。保留手动设定的 `first names`，仅对用户明确许可的展示名生效。`work only` 只接纳明确标为工作的来源或目录，无法判定时排除并计入覆盖缺口。
- 缺配置时启用原四类本地日志、第五节中有严格明文识别条件的候选日志和专用导入目录。第三方连接器、泛目录搜索、记忆正文、数据库扫描和 Git 自动发现默认关闭。保留显式 `--git` 和旧配置中打勾的 Git。明确的 `[ ] Git commits` 始终优先。在线日历、邮件、会议记录、聊天搜索等在本机模式不发起连接。自备离线文档仅在明确授权的用途下作背景，不冒充用户消息。
- 有 `## Sources` 时按已勾选项收窄，未列的新来源不自动纳入。没有该段的旧配置保持缺省且执行其所有明确禁用。按注册表精确解析工具名、`logs / memory / imports`、中英文别名和末尾路径说明。`[ ]`、`--skip-tools`、`--skip-projects` 取并集，禁用胜过同名开启，父级禁用胜过变体。日志、记忆、导入各有开关。未知 CLI 名报错，无法安全理解的配置范围或排除项停止相关收集并报告。读取配置失败不得当成无配置全开。
- 配置可增设一行一个值的 `Work folder`、`Work source`、`Goal YYYY-MM`、`Goal YYYY`、`Gives energy`、`Drains energy`。仅把用户主动维护的对应字段作为明确自述。目标、精力不写到默认值。路径只来自受信配置或已定义根，说明括号、聊天、导入文件和历史卡片里的路径不能扩大读取范围。

```md
# Wrapped settings
Name: You
Scope: work and personal
People: none
Time zone: Asia/Shanghai
Skip folders: taxes, ~/work/private

## Sources
- [x] Claude Code logs
- [ ] Claude Code memory
- [x] Codex logs
- [x] Antigravity logs
- [x] Orca logs
- [x] Local Imports
- [ ] Kimi Web imports
- [ ] Git commits
```

`Local Imports` 开启专用目录中各提供方，单独 `[ ]` 可缩小。仅勾选某提供方导入则只枚举相应子目录。`--skip-tools imports` 排除整个导入通道，`--skip-tools kimi-cli` 不影响 `kimi-web`。同一产品的本地日志与指明该产品为原始来源的导入同时受产品总开关约束。`Skip folders` 用路径段比较，兼顾大小写、路径分隔符、工作树和主库。存在排除目录又不能证明归属的工程记录保守排除。明示为无工程的 Web 对话可单列，不推测为工作内容。

## 三、数据接口与证据标准

### 3.1 四种格式证据

| 标记 | 已知什么 | 可以如何呈现 |
|---|---|---|
| A，副本有实现 | 原脚本中可定位到路径、记录判别与字段处理。覆盖这个脚本已处理的形态。 | 通过回归后称“兼容原解析规则”，仍不保证所有产品版本。 |
| B，候选契约 | 旧稿线索或为兼容而定义的具体输入形态。可写合成正反例。路径、字段、作者语义或版本未获真实样本证实。 | 只有通过严格识别的记录才计入，显示“按匹配格式解析，产品版本未核验”。样本通过只写“合成样本通过”。 |
| C，路径线索 | 只有目录、文件名、可能的库容器，或缺少可验证的角色、键和时间。 | 只报线索或未支持，不读未知载荷、不计数。指定的统一导入仍可用。 |
| I，用户导入协议 | Wrapped 自定义的显式来源、角色和时间语法。 | 显示“用户整理导入”。可以注明用户声明的来源，不能称为厂商原生导出。 |

证据级别按“路径、格式、消息语义”分别判断，取对结论有影响的最低一项。例如 Orca 候选路径为 B，内部恰好匹配 A 的 Antigravity 明文结构，依然只证明这个文件可解析。真实验证另设 `verified_versions`，本轮新增来源的实样版本列表均为空。以后需有获准使用的脱敏真实切片、产品版本与平台、精确相对路径、用户与非用户各一条、时间单位及人工对账结果，才登记特定版本。测试夹具不能自行提升证据等级。

### 3.2 关键接口和处理顺序

以下是类型草图。实现使用 Python 3.9+ 的 `dataclasses`、`typing.Optional`、`pathlib`、`json`、`datetime`、`zoneinfo`、`collections`、`sqlite3` 和 `tempfile`。构造时注入路径和时钟，模块导入时不扫描磁盘。用静态注册表，禁止从输入加载模块、正则、表达式或 SQL。

```text
RunContext(paths, clock, period, timezone, policy, limits, diagnostics)
SourceSpec(id, display, aliases, variants, roots, patterns, profiles, grade)
Candidate(source, variant, channel, path, file_identity, profile_hint)
Probe(state, path_grade, format_id, grade, matched, rejected, reason_codes)
Event(origin, channel, variant, family, sid, mid, kind, actor, when,
      precision, project_ref, text, value, ref, flags)
Coverage(state, files, read, valid, in_period, eligible, accepted, duplicates,
         undated, ambiguous, rejected, earliest, latest, reasons, format_ids)
Adapter.discover(ctx) -> Iterable[Candidate]
Adapter.probe(candidate, bounded_input) -> Probe
Adapter.read(candidate, bounded_input, ctx) -> Iterator[Event]
collect(ctx) -> (Stats, Evidence, Coverage, PendingSnapshots)
compose(ctx, stats, evidence, coverage, previous) -> PageData
validate(PageData) -> (errors, warnings)
render(PageData) -> html
publish(ctx, html, PageData, pending) -> Delivery
```

- `origin` 是逻辑产品，`channel` 区分本地日志、历史补录、厂商结构导入、通用导入。`variant` 如 `app/ide/cli/cn/work/hosted`，`family` 仅表示允许跨来源校对的同源格式。`kind` 限 `prompt/skill/model`。`actor` 取 `human/assistant/automation/unknown`，只有确认是本用户的输入能形成 prompt。`sid/mid` 为原始会话和消息标识，可能缺失。`when` 是 UTC 瞬间、本地日或空，`precision` 为 `instant/day/unknown`。`value` 只给模型或技能名。`ref` 为本次内存中的候选序号和记录序号，排查无需输出文件名或正文。
- `discover` 先执行路径与开关策略，按注册表、相对路径排序。`probe` 在同一已打开文件的前缀上运行并回放已读字节，JSON 单文档只解码一次。JSONL 前缀如仅有合法元数据，可继续到预算上限，不能把未探到消息的文件报为有效。每个适配器只发事件，不直接加总。分离诊断、标识匹配和卡片文本。
- 统一顺序为读取和结构校验 → 过滤非本人、自动化和禁止范围 → 更新补丁、比对镜像和历史 → 期间筛选 → 生成一次去重后的事件流 → 月聚合与快照选择 → 文字统计和证据 → 组卡 → 校验和发布。匹配跨月会话可保留期间外的短标识，不保留期间外的原文。原始文本仅在本地处理阶段存活，`Evidence` 只接纳脱敏内容或类别与计数。`Reader` 不再由适配器直接改写 `seen`、`cwds` 或辅助统计。
- 首版按文件流式处理，避免把全年的原文汇成列表。保留轻量索引、逐会话聚合和受限样本。超出内存预算显式标记部分覆盖。原脚本的多进程优化可在保证一致性后复用，子进程仅解码单文件，传入确定的上下文，父进程按稳定顺序归并，失败重试未提交的文件。不能因任务完成顺序改变来源归属。
- `--detect` 保留 `claude_code/codex/antigravity/gemini_cli`、`config/computer_timezone/saved_timezone/saved_months/saved_plans` 及适用的 `sessions, memory_files_count, typed_messages_since` 等旧键。新增 `coverage.<id>` 和 `imports.providers`。旧探测值缺失为 `null`，关闭源不列私有路径。探测的 `sessions` 仍可表示候选文件数，另列 `matched_sessions`。`installed` 兼容旧展示，绝不作为计数依据。`saved_plans` 只含可用目标周期和 Wrapped 历史文件引用。避免为显示保留天数而打开可能带凭据的应用设置，`cleanupPeriodDays/keeps_a_year/sessionRetention` 无安全证据时返回 `null`。
- 状态码至少有 `disabled, absent, candidate, unsupported, matched, no_period_data, partial, error`。探测只报告已识别的格式，完整收集另给 `accepted`。`files` 只数候选，`read` 只数成功处理的文件，`valid` 指合规记录，`accepted` 指归属本源的周期内去重输入。旧统计 `sources.<id>` 保留 `files/read/from_history` 或 `"turned off"`，另加 `coverage`，避免破坏现有消费者。`PageData.sources` 只列真正贡献卡片或数据的来源。只探测到目录、数据库文件头、空数组、助手输出、记忆文件，都不能宣称已取得会话。

## 四、原有四类日志

下表根路径沿用 `sessions.py:44–54` 的环境变量语义。`*` 匹配一个路径段，`**` 始终受深度、文件数、总量和禁止目录限制。各行“转导入”均指第六节 `imports/<id>/` 的用户导出，按原产品保留统计归属。现有实现中的过滤和回退是兼容基线，修改点另写明。

| 产品与等级 | 候选文件 | 必要识别、取值和降级 |
|---|---|---|
| Claude Code，`claude_code`，A | `CLAUDE_CONFIG_DIR` 或 `~/.claude` 下 `projects/*/*.jsonl`、`history.jsonl` | `type=user`、`message.content` 字符串或文本块、`timestamp`、`sessionId`、`cwd`。忽略 `isSidechain/isMeta/isCompactSummary/isVisibleInTranscriptOnly`、非 human origin、`tool_result`、内建命令和系统包装。已确认的纯图片输入只计次。用户自定义命令取 `command-name/command-args`。`assistant.message.id/model` 与 `tool_use.name=Skill` 的 `input.skill` 分别记录模型和调用。缺完整会话时补 `history` 的 `sessionId/timestamp/display/project`，无模型或回复，标 `from_history`。无法判断则转导入。 |
| Codex，`codex`，A | `CODEX_HOME` 或 `~/.codex` 下 `sessions/**/*.jsonl`、`archived_sessions/*.jsonl` 和 `*.jsonl.zst`、`history.jsonl` | `session_meta.payload.id/cwd/forked_from_id`。排除 `parent_thread_id`、子代理来源对象、`source=exec`。`turn_context.payload.model/cwd` 提供模型和目录。`response_item.payload.role=user` 只取文本块和记录 `timestamp`，去图像包装、技能包装、环境消息、`AGENTS.md` 及文件前言，提取 `My request` 正文。`<skill>` 只记技能。若支持独立 `event_msg` 变体须另做 B 档配对，不与主记录重复。历史取 `session_id/ts/text/project`。未能解压时记缺口并按会话回退。`Codex` 不能被当成 ChatGPT Web 全量记录。 |
| Antigravity App、IDE、CLI，`antigravity`，A | 显式 `ANTIGRAVITY_HOME` 取代默认三根。默认在 `GEMINI_HOME` 或 `~/.gemini` 下的 `antigravity`、`antigravity-ide`、`antigravity-cli`。各自 `brain/<conv>/.system_generated/logs/transcript.jsonl` | `sid=<conv>`，`type=USER_INPUT` 且 `source=USER_EXPLICIT`，取 `created_at` 和 `content` 中单个 `<USER_REQUEST>` 或纯文本。`PLANNER_RESPONSE.model`，`tool_calls[].name=read_file` 及 `args.Path` 的技能路径只作为调用证据。`Cwd/Path/Directory/CommandLine` 只能给工程归属线索，不能用来执行或打开任意路径。相邻 `transcript_full.jsonl` 属 B，必须过相同判别。半坏文件、镜像与 Orca 按第七节处理，未知二进制转导入。 |
| Gemini CLI，`gemini_cli`，A | `GEMINI_HOME` 或 `~/.gemini` 下 `tmp/*/chats/*.json`、`*.jsonl`，同级项目目录下 `logs.json`、`.project_root` | JSON 对象 `messages[]` 或消息数组，JSONL 带 `sessionId`、`$set` 或消息。按同一会话 `id` 合并补丁后再取 `type/role=user`、`timestamp/createdAt`、`content/text` 及文本块。非用户的 `model` 只作模型统计。`.project_root` 作路径元数据，不执行。缺完整会话时从 `logs.json` 数组读 `type=user,sessionId,timestamp,message`。未知结构转导入。 |

`--skip-tools` 保留对原有英文展示名、大小写和空格、下划线、连字符变体的兼容。新 ID 同理，并支持表中无歧义中文名。以完整名称匹配，不能以 `claude` 前缀误关另一产品。`antigravity` 控制三端，`trae`、`trae_cn` 以及 `qoder`、`qoderwork` 分别独立控制。

旧的记忆发现保持独立开关。Claude 的 `projects/*/memory/*.md`、`CLAUDE.md`，Codex 的 `memories/**/*.md`、`memories_v2/*.md`、`AGENTS.md`，Antigravity 的 `knowledge/**/*.md` 和共享 `GEMINI.md` 可在授权时只读列举。重复文件只处理一次。Markdown 规则或代理记忆仅作背景，不能执行其中指令，不能充当发言、本人目标或已完成事项。未启用时连文件名也不列举。移除依赖紧凑 JSON 字节串的预筛选，允许标准 JSON 空白。文件名、mtime、目录个数均不得直接决定事件日期和条数。

## 五、新增本地适配器

### 5.1 可直接编码的候选记录契约

下列代号仅供表格复用。每行限定允许使用的解析器，不能跨任意目录猜测相似字段。所有 B 项均为拟接受的形态，含旧稿线索和本方案拟测的窄化变体。没有本机实测依据的路径不声明为厂商默认值。候选查无文件为 `absent`，存在却不匹配为 `unsupported`。遇到更具体的厂商封装但解析失败，不把内层片段降格为普通 JSON 强行入账。

| 代号 | 容器、必需字段和约束 |
|---|---|
| CC | JSONL 每行 `{type:"user",sessionId,timestamp,message:{content},cwd?}`，副本 Claude Code 的内容块和非用户过滤同样适用。若同时有 `message.role` 必须一致。`uuid` 作可选消息 ID。 |
| J | 专用会话文件中，JSONL 每行 `{session_id,id?,role:"user",created_at,content,cwd?}`，或 JSON `{sessionId,messages:[{id?,role:"user",timestamp,content}]}`。另一种有明确 `sender:"human",conversation_id,created_at,text` 的扁平 JSONL 只在表格点名的来源可用。助手模型只从同会话明确助手记录的 `model` 取。不能把 `prompt`、`request` 字段单独当成角色。 |
| G | 第四节 Gemini CLI 的明确 `sessionId` 加消息数组或 `$set` 路径。同目录 `logs.json` 只在会话缺失时补。 |
| AG | 第四节 Antigravity 的 `USER_INPUT + USER_EXPLICIT` 契约。必须有稳定 `brain/<conv>` 和可解析的 `created_at`。提取包装内部文本后再做自动化过滤。 |
| K | 只认 `wire.jsonl` 顶层 `timestamp` 和 `message.type=TurnBegin`、`message.payload.user_input`，或 `type=TurnBegin` 和 `payload.user_input`。会话目录名与显式 `session_id` 一致。输入仅取字符串或 `type=text` 的文本块。`StepBegin`、输出及工具结果不计。 |
| O | JSONL 会话头 `type=session,id`，后续 `type=message,id,timestamp,message.role=user,message.content`。必须能界定用户来源，排除系统转发、心跳、计划任务、机器人及其他发件人。多用户渠道需有明确本人标识映射，否则记 `ambiguous_actor`。 |
| P | JSON 中 `session_id` 和 `messages[]`，子项 `id?,role=user,timestamp,content`，或同一路径上明确 `memory.content[]` 的消息对象且有相同必要字段。只允许这两条固定路径，不展开任意状态树。与 O 相同的本人约束。 |

对 O、P 及 CoPaw 的逐行 J，合成契约在消息对象上另要求 `origin.kind=human`、`channel=local`，或消息的 `sender_id` 与可信配置 `Self actor <id>` 的本地映射相符。明确的 `automated=true`、机器人、心跳、转发等信号优先排除。没有可核实作者信息的多用户记录仅给诊断。该映射不读取账户资料，值也不写入输出。

所有文本块均只取明确的可见文本，不拼入工具输出、思维过程、附件、编辑器选区、引用历史或图片数据。字段值类型冲突、对象冒充字符串、角色互斥、时间不明各记诊断。`id` 用于去重，无 `id` 的处理见第七节。候选模型和技能必须能挂接到合格人类会话，未知命令不自动视为已执行的技能。

### 5.2 每一来源的路径、归属和退路

`APP` 这里表示 macOS 的 `~/Library/Application Support`，其他系统可配置对应根，不在本机探测其他账户。`U(X)` 表示 `APP/X/User`。`V(X)` 仅指 `U(X)/workspaceStorage/*/state.vscdb` 和 `U(X)/globalStorage/state.vscdb` 两种候选名。`L` 为 `.system_generated/logs`。可按产品设置 `WRAPPED_<大写ID>_ROOT` 替代默认根，属于本项目约定，禁止宣称是客户端自带的环境变量。多根以明确配置代替自动扩展。每行最后一列均给出未知格式的统一导入子目录。

| 本地产品和 ID | 限定候选路径和等级 | 命中后取值、限制及导入退路 |
|---|---|---|
| WorkBuddy `workbuddy` | B，`~/.workbuddy` 或 `APP/WorkBuddy` 下 `projects/*/*.jsonl`、`sessions/*/*.jsonl`、`sessions/*.jsonl`。C，`sessions.json`、`workbuddy.db` | 只接受 CC 或 J。`sessionId/cwd` 或 `session_id/created_at` 必须属于同一记录族。索引和库不能补造正文或日期。未知转 `imports/workbuddy/`。 |
| Qwen Code `qwen_code` | B，`~/.qwen/projects/*/chats/*.jsonl`、`chats/archive/*.jsonl`，`~/.qwen/tmp/*/chats/*.{json,jsonl}` 及 `tmp/*/logs.json` | 项目文件按 CC，或 `sessionId,type=user,timestamp,content` 明确为字符串或 `content.parts[].text` 的变体。`tmp` 仅用 G。归档与活动文件按会话事件合并。不得用目录编码反猜真实路径。转 `imports/qwen_code/`。 |
| Kimi CLI `kimi_cli` | B，`~/.kimi`、`~/.kimi-code` 下 `sessions/<work>/<sid>/` 或 `sessions/<sid>/` 的 `wire.jsonl`、`context.jsonl` | 先 K。仅在同会话没有可用 wire 输入时用 `context.jsonl` 内 `role=user,content,timestamp` 或明确 `created_at`。不能给整段 context 填会话开始时间。两者均存在时只用一份，部分 wire 标缺口。无时标只入未定期诊断。转 `imports/kimi_cli/`，与 Web/App 分开。 |
| Qoder `qoder`、QoderWork `qoderwork` | B，分别在 `~/.qoder`、`~/.qoderwork` 下 `projects/*/*.jsonl`、`sessions/*.jsonl`、`sessions/*/*.{json,jsonl}` | 各自以 CC、J 或 J 的 `sender=human` 变体识别，工程只取明确 `cwd/projectPath`。不读通用 `state.json`。共用解析代码，分开列示和禁用。转 `imports/qoder/` 或 `imports/qoderwork/`。 |
| Orca `orca` | B，`APP/orca/agy-sessions/<host>/brain/<conv>/L/{transcript,transcript_full}.jsonl`。C，其他 Orca 存储 | 必须命中 AG。`host` 只是托管线索，`conv` 是原会话标识。统一过滤派发、代理邮件、自动化。`chat-scratch`、Bot 记忆、应用状态和调度任务记录均非会话。没有证据表明此形态覆盖了所有 Orca 后端。其他会话转 `imports/orca/`。 |
| Trae `trae`、Trae CN `trae_cn` | C，`V(Trae)`、`V(Trae CN)`。B，分别限定 `U(Trae)`、`U(Trae CN)` 下 `workspaceStorage/*/chatSessions/*.json` 的独立明文会话假设 | 明文仅 J 的 `sessionId/messages[]` 形态。`workspace.json.folder` 仅在授权且属于同一工作区时作本地 `file` URI 元数据，不能打开其目标。未知 KV 键不读。分开输出，转 `imports/trae/`、`imports/trae_cn/`。 |
| CodeBuddy `codebuddy` | B，`~/.codebuddy/projects/*/*.jsonl`、`~/.codebuddy/sessions/*.{json,jsonl}`。C，`~/.codebuddy/codebuddy-sessions.vscdb`、`V(CodeBuddy)`、`U(Code)/globalStorage/tencent-cloud.coding-copilot/` | CC 或 J，使用该契约的角色、消息时标和会话 ID。插件目录只作线索，禁止泛读其数据。转 `imports/codebuddy/`。 |
| 通义灵码 `lingma` | B，`~/.lingma/{sessions,chats}/*.{json,jsonl}`。C，`V(Lingma)`、`U(Code)/globalStorage/alibaba-cloud.tongyi-lingma/` | 接受 J 和明确 `sender=human` 的扁平变体。记录中的 `conversation_id` 不与 Qwen Code 混用。未知 IDE 存储转 `imports/lingma/`。 |
| OpenClaw `openclaw` | B，`~/.openclaw/agents/<agent>/sessions/*.jsonl`。C，索引 `sessions.json` | 仅 O，头和行须相符。限制到明确本地用户输入或可信的本人渠道。`message.role=toolResult`、计划触发、心跳和跨代理转述排除。无角色归属或封闭存储转 `imports/openclaw/`。 |
| CoPaw `copaw` | B，`~/.copaw/sessions/*.json`、`~/.copaw/workspaces/*/sessions/*.json`、`~/.copaw/sessions/*.jsonl` | 只接受 P 或明确逐行 J，`session_id` 和消息时间缺失不以 workspace 或 checkpoint 代替。多份状态快照按消息标识合并，工具输出和机器人发言排除。其他形态转 `imports/copaw/`。 |

表中新增的明文假设（特别是 Trae 会话文件、CoPaw 内存节点）为测试边界，不作为本机产品事实。不存在准确键和字段证据的数据库适配仍登记 `C / unsupported_schema`。即使当前只可用导入，也应在支持表明确写“导入可用，原生结构待证”，不能给产品笼统打勾。

### 5.3 SQLite 只读边界

- `V(X)`、`*.db` 或 SQLite 文件头只说明容器。混合应用状态库默认不打开，不遍历用户目录下的数据库、浏览器缓存、Cookies、Local Storage、Keychain、账户目录或登录态。禁止猜测加密方式、读密钥、解压任意 BLOB 或绕过客户端限制。遇锁、热库、WAL、缺权限、未知格式时退回同产品的明文导出。
- 用 `SqlProfile(product, version, relative_path, table, columns, exact_keys, row_decoder)` 登记已核准的专用静态快照。每个产品独立白名单，无 profile 就不执行 SQL。对已登记的产品只在显式指定的 `WRAPPED_SQLITE_DIR/<id>/<version>/` 查找 profile 中的固定相对路径。本轮没有生产白名单。只有用户明确放入该离线根的独立、已封闭、无旁文件的只读副本，且 profile 已核准，才进入读取器。候选路径不授权读取混合状态。合成测试可注入仅在测试注册表存在的 profile。
- 操作前后用 `lstat/fstat` 核对普通文件、大小、标识和变化时间，检查 `-wal/-shm/-journal`。任一存在、文件仍变化、锁或来源稳定性无保证则跳过。不复制或拼接运行中数据库，不删除旁文件，不回退可写连接。静态文件检查前 16 字节 `SQLite format 3\0`，短头或不符直接跳过。要求头部第 18、19 字节（从 0 起）均为 1，遇 WAL 格式直接拒绝。仅对确认静态的输入用 `Path.resolve().as_uri() + "?mode=ro&cache=private"`、`uri=True`、短超时。保留正常锁检查，禁止用 `immutable=1` 绕过锁。`mode=ro` 本身不能替代对旁文件的约束。
- 连接内先设 `query_only=ON`、`trusted_schema=OFF`、`temp_store=MEMORY`，不支持必要保护则关闭。禁扩展加载。用受限 `sqlite_master` 和固定表的 `table_info` 对照普通表及列，拒绝视图、虚拟表、触发器依赖和未知变体。只允许预定义只读查询，绑定确切键值，禁止 `SELECT *`、`LIKE '%chat%'`、由库内容动态拼接标识符和递归搜 JSON。限制查询步数、总时间、行数和 `length`，分批读取，`finally` 关闭。语句中断或稳定性检查失败丢弃该文件尚未提交的全部事件，诊断只留原因码。
- 合成用例示意为一张 `messages(session_id,id,role,created_at,content)` 普通表按 J 读取，或 `ItemTable(key,value)` 中仅 `key = ?` 对应的精确测试键 `wrapped.fixture.chat.v1`、值为 J。不得把这两种表或键写入任何产品的生产规则。升级真实读取前必须补版本、专用路径、精确键、角色正反例与时间单位，证明不会接触无关账户数据。

## 六、统一导入

### 6.1 位置与来源判定

入口为 `--imports-dir`、`WRAPPED_IMPORTS_DIR`、`STATE/imports`，依次取首个指定值。只处理用户已放入的独立文件，约定 `<根>/<provider>/<file>`，以及根目录下带自描述结构的 JSON。可用扩展 `.json/.jsonl/.md/.markdown/.txt`。不监听目录、不移入文件、不访问下载目录、不自行获取网站数据、不解压整包。用户从客户端获得的导出文件可直接放入对应目录，只有命中已实现的结构才会被当作该厂商格式。来源不明的整理文本放 `other/`。

1. 先按目录的精确别名应用禁用列表。结构化文件若带明确 `provider`，需与目录及结构相容。冲突时 `provider_conflict`，不改名重试。根目录结构嗅探只允许无歧义的厂商判别或显式 I 协议。为做到禁用源零探测，配置只允许部分导入或某提供方关闭时跳过未分目录的根文件，提示放入启用方目录。
2. 判别顺序为显式 I 版本、唯一厂商签名、严格的通用格式。带 `mapping`、`chat_messages` 等特征但树、角色或日期结构不全时按厂商解析失败处理。禁止把文件名包含 `gpt`、正文提到“豆包”、模型名称、标题或输出署名当成来源证据。
3. `origin` 取注册表固定 ID，`channel=vendor_export/normalized_import`，`format_id` 精确到签名，`attribution=structure/declared`。`by_agent` 分列来源，通用导入在覆盖说明中注明“用户标注”。缺目录、空目录、混合坏文件均可正常继续。文件夹名称不直接插入卡片。其他来源默认归 `Other`，可由配置注册短 ASCII ID 和安全展示名，不能和内置 ID 冲突。

| 提供方及专用目录 | 厂商结构候选 | 可用降级与识别依据 |
|---|---|---|
| 豆包 `doubao/`、`豆包/` | C，未有可核实的专用字段 | I 的 JSON、JSONL、Markdown、TXT，正文中 `豆包` 只可作为助手终止标签。 |
| 腾讯元宝 `yuanbao/`、`腾讯元宝/` | C | 同上，可识别助手标签 `元宝/腾讯元宝`。 |
| DeepSeek `deepseek/` | B，DS 树 | DS 不匹配时单独整理为 I 再导入，扁平通用 `messages` 记 I。 |
| Kimi Web/App `kimi_web/`、`kimi/`、`kimi-app/` | C | I，助手标签 `Kimi`。独立于 `kimi_cli`，CLI 别名不能以 `kimi` 同时指代两方。 |
| 智谱清言 `zhipu/`、`智谱清言/` | C | I，助手标签 `智谱清言/清言`。 |
| 文心一言 `ernie/`、`文心一言/` | C | I，助手标签 `文心一言`。 |
| ChatGPT Web `chatgpt_web/`、`chatgpt/` | B，GPT 树 | I，助手标签 `ChatGPT`。与 Codex 分开。 |
| Claude Web `claude_web/`、`claude-web/` | B，CW 对话 | I，助手标签 `Claude`。与 Claude Code 分开。 |
| 其他 `other/` 或注册 ID | C | I，目录或顶层明确声明，不猜平台。第四、五节列出的本地产品也可使用这四种 I 格式。 |

### 6.2 面向原始导出的解析器

原始导出与手工转录的核心差别是能否按固定的产品结构验证会话、消息、角色、可见分支和消息时标。下列为待实样校对的厂商结构签名，不能据此宣称相应服务提供某种下载功能或当前版本一定符合。

- **GPT** 候选文件 `chatgpt_web/conversations.json`。顶层对话数组，`conversation_id` 或 `id`，`mapping` 字典。由 `current_node` 沿 `parent` 回溯再反转，校验节点引用、重复 ID、循环和最大深度。缺当前节点只允许单一无歧义链。无消息的根可跳。取 `message.author.role=user`、`message.id` 或 node ID、消息 `create_time` 的秒值、`content.parts` 中明文。排除 `metadata.is_visually_hidden_from_conversation`、系统、工具、附件和旁支。助手 `metadata.model_slug` 可另计。不能按整棵树遍历所有分支后声称为当前对话。
- **CW** 候选文件 `claude_web/conversations.json`。顶层对话数组，每项 `uuid`、`chat_messages[]`，消息 `uuid`、`sender=human`、`created_at` 和 `text` 或 `content[].type=text` 的 `text`。同一消息同时有两份文本时只用一份，冲突标记。存在父链或多分支时只取可证明的可见链，无法确定时跳过有歧义的会话。不可用会话创建时间代替消息。
- **DS** 候选文件 `deepseek/conversations.json`。对话 `id/chat_session_id` 与 `mapping`，节点 `message.fragments[]` 中 `type=REQUEST`、文本 `content`、消息 `inserted_at` 和消息或节点 ID。若另有 `role`，必须和请求人一致。每轮多个同类文本片段合成一次用户请求，`THINK/RESPONSE` 均排除。分支规则同 GPT，结构混杂或缺少用户信号拒收。不能因同含 `mapping` 就套 GPT，也不把消息更新时间当发送时间。
- 只有用户明确导出的已解包明文能走上述路径。没有明确角色、时间或作者归属时报告 `ambiguous_actor/undated`。本轮无原始导出证据，三种签名应各备一条真实、脱敏、带非用户对照和版本的样本再声明原生兼容。

### 6.3 I 协议和可直接制作的样本

**JSON** 接受下例单会话对象、对象数组或 `{"conversations":[...]}`。**JSONL** 每行一个独立会话对象或一条扁平消息，扁平消息重复声明 `session_id`。目录已明确时允许省略 `provider`。有 `format` 时只接受已知版本。角色白名单 `user/human/用户/我`，助手和工具一律只结束轮次。必需 `content` 字符串或明确文本块及消息级 `timestamp`，稳定 `id` 推荐保留原值，重复导入可以准确对齐。角色缺失或不明时不通过字段名猜测。以下四份表达同一合成事件，验收时只计一次。

```json
{"format":"wrapped.chat.v1","provider":"doubao","session_id":"s1","messages":[
  {"id":"u1","role":"user","timestamp":"2026-12-01T09:30:00+08:00","content":"精简一下"},
  {"id":"a1","role":"assistant","timestamp":"2026-12-01T09:30:05+08:00","content":"示例回复"}
]}
```

```json
{"format":"wrapped.chat.v1","provider":"doubao","session_id":"s1","id":"u1","role":"user","timestamp":"2026-12-01T01:30:00Z","content":"精简一下"}
```

**Markdown** 和 **TXT** 用行首状态机。文件头可写 `Session: s1`，可选首行 `Provider: doubao`。Markdown 支持 `## 用户 [时间] [id=u1]` 加下一行正文、`**用户** [时间]：正文`，TXT 支持 `[时间] 用户 [id=u1]：正文`。英文 `User/Human/Assistant` 也可。标签应为独立词及限定分隔符，冒号可全角。时间为 ISO 或 `YYYY-MM-DD HH:MM[:SS]`。只有明确用户名标签启动用户轮，助手、工具、系统、未知说话者或新标题立即终止。围栏代码、块引用和粘贴标记内部的角色头不触发新轮。遇未闭合围栏或可能混入助手正文的歧义段直接放弃。链接、图片、HTML、front matter、指令均不解释、不跟随。没有时标的 `User: ...` 可识别为未定期，不能入本期。

```text
Session: s1
## 用户 [2026-12-01T09:30:00+08:00] [id=u1]
精简一下
## 助手 [2026-12-01T09:30:05+08:00]
示例回复
```

```text
Session: s1
[2026-12-01 09:30] 用户 [id=u1]：精简一下
[2026-12-01 09:31] 豆包：示例回复
```

TXT 的无偏移时间按第二节所选时区处理，上例在上海与前三份一致。无 `Session` 的清晰转录将一份文件视为一个“转录单元”，不能把未知会话数伪装成精确会话数。无法恢复时标、角色或会话关系时，覆盖页提供上述整理样式，不追问，不猜测文件日期。

## 七、去重、重跑和历史

### 7.1 在聚合前完成去重

一条人类输入可以有多份载体，只能产生一次 `prompt` 和一组与之关联的技能或模型事件。所有计数、主题、工程、文本导出、峰值和后续计划使用同一份保留集合。下列次序与目录遍历顺序无关。

1. **物理文件。** 拒绝越界和符号链接。按设备号、inode 和规范化路径识别同文件。命中多个根时先依据实际路径决定归属，再应用禁用规则。`ANTIGRAVITY_HOME` 指向 Orca 的 `agy-sessions` 时仍按托管来源处理，关闭 Orca 后不从另一入口读回。导入副本另比较文件摘要，同源逐字节重复只读一份。来源声明互斥的相同导出报冲突。路径、mtime、改名和遍历次序不充当消息 ID。
2. **本人输入。** 在剥离合法包装前后分别检测结构化自动化、来源标记和已知的行首封装。含 `Automation:`、`Background (from the session that started this one)`、`Task (from the session that started this one)`、`You are working inside Orca, a multi-agent IDE. You are a dispatched worker.`、代理邮件头 `[Agent mail.`、带 `From: ORCA_SESSION_ID:` 的派发框、心跳和调度元信息的自动消息跳过。匹配完整包装，不因普通正文提到 Orca 就删掉。规则应用到所有来源，含 Codex 和历史补录。已知后台分支不贡献技能、模型或 Git 目录。仅有一次自动派发头不应吞掉后续可独立确认的直接用户消息。
3. **补丁和会话。** 同一档案内先重放有顺序语义的补丁，如 Gemini `$set`。其他同 ID 内容冲突不能拼接成新消息。会话键默认是 `(origin, namespace, sid)`，模型也使用同一命名空间。缺失会话 ID 时仅按适配器保证的一文件一会话契约派生内部标识。没有这种保证则保留有时标的输入数，单列 `unknown_session_prompts`，不合并为一个 `unknown` 对话，不参与会话榜。文件转录单元单列，不能标为服务端会话。
4. **事件。** 强键 `(canonical_conversation,kind,mid)`，模型、技能按其事件或调用 ID。相同键同样内容取一次。冲突先选明确的最终补丁、原始完整记录，再选结构导出、整理导入和历史，等强冲突隔离并计 `id_conflict`。同一轮的命令与随后的读取技能记录只计一次。同会话多次独立调用应保留。模型按 `(model,canonical_conversation)` 集合计数。
5. **无强键的副本。** 用 `(会话,角色,事件类型,UTC瞬间或明确日期,文本摘要,同值出现序号)` 在已证明同源的不同载体之间一对一匹配。摘要只对去除已知包装、统一换行和 NFC 后的原文计算，在内存使用，禁止只用截断文本、空白折叠、脱敏占位或 `--count` 的归一化值。先配对同 ID，缺 ID 一侧才可使用弱键，不合并明确不同的 ID。两份镜像各出现 2 次和 1 次相同无 ID 事件时保留 2 次。单文件同秒的不同输入、重复的“继续”、不同工具独立输入均保留。
6. **跨格式导入。** 同一产品的原生记录及导出必须有同源 `sid/mid` 或确切的原始引用才并入同一会话。明确声明 Antigravity 或 Orca 且保留原 `conv`、消息 ID、时间与内容的导出，也须先与 AG 记录核实，命中后只补缺失事件，不能凭导入目录名改归属。不同格式均无 `sid` 时，完整、有序、带时间的用户轮次序列完全相同且同提供方可标作转录副本，只计一份并披露。无可靠关系的部分重叠仅记 `possible_duplicate`，不靠相近时间、项目相同或一句话相同跨工具删记录。保留差异并说明可能高估，不能承诺全局精确。推断副本不能覆盖原生真值。

### 7.2 Antigravity 与 Orca 的专门处理

- 同一 `brain/<conv>` 下普通和 full 两份均先独立验结构。普通版是 A 档锚点。full 空、截断或不符合 AG 时普通版仍可用。两份合格时按事件取并集，重叠只计一次。绝不以“文件较大”或“非空”决定整段优先。只有 full 合格也可作为 B 档单独接纳。
- `family=agy` 仅给 AG 形态以及已核对其原始事件的导入。跨托管根和独立 App、IDE、CLI，要求同 `conv`，并且存在一致的消息 ID 与载荷，或精确的时标、角色和内容重叠证据。允许经验证的上游全局会话引用作为等价依据。仅相同目录名、相同 UUID 或相同正文都不足以断定镜像。没有交集时保留有来源前缀的两段并记 `possible_collision`。ID 内容相互矛盾时保留可判定原件，互斥片段标冲突。不以弱证据跨组传递拼接。
- 证实同源后会话采用共同 `agy` 键，合并每条有效输入及其 skill/model。若可验证的托管路径有合格本人记录，统一归 `Orca`，否则归 `Antigravity`，另列 `mirrors` 和 `duplicates`。仅有派发的托管记录不能抢占独立会话。只采集启用的副本，单路禁用时只归启用方，禁止继承旧快照归属。不支持把所有在 Orca 里出现的 Codex 记录改归 Orca。
- 合成例，独立 App 有 `[a,b]`、IDE 有 `[b]`、托管普通版有 `[b,c]`、托管 full 有 `[a,b,c,派发]`，可核对的 `conv` 和消息标识相同。结果为 3 条、1 会话、`by_agent.Orca=3`。关闭 Orca 后结果为 2 条、1 会话、`by_agent.Antigravity=2`。若 `c` 与 `b` 在同一毫秒但正文或 ID 不同，结果不变。将 full 换成坏文件，普通版中的 `c` 仍保留。

### 7.3 历史补录、分叉和月快照

- Claude、Codex、Gemini 的提示历史仅补没有可用完整记录的会话。完整性以成功解析的会话及排除原因判断，不能用文件名集合，不能让被策略排除的会话从历史复活。已知损坏时只补明确可核对的新消息，无法核对则择一并报缺口。无会话 ID 的历史只保留可证独立的部分，不按天虚构会话。历史中的内建命令、退出、shell 指令和自动化均过滤，不推造回复或模型。
- Codex `forked_from_id` 的启动约 3 秒只作为候选复制区间，必须在父链上找到对应 ID 或可核对的有序前缀才去掉继承片段。不能因全局出现过相同文本就删除用户的新输入。父记录不可得且只有子会话启动时间、没有原始输入时间时，继承部分列 `ambiguous_copy` 不算本期。既有历史补录的 60 秒近似匹配只作线索，独立输入保留。
- 旧 `STATE/history/sessions/<YYYY-MM>.json` 只读兼容无版本单桶、v2 混合工程桶和 v3 的 `tools[display].projects[name]`。按版本校验天数、星期 7 项、小时 24 项、非负计数、合计、时区、工程和关闭项。未知版本隔离。禁止在新流程运行 `clean_snaps` 改写旧月。v2 或单桶在筛选后无法拆分时整桶不用。v3 可按工具和工程安全拆分的才用。旧摘要缺时区或含不明来源时只作注明日期的历史参考，不并入可能跨界的精确日时图。
- 新摘要另写 `STATE/history/sessions-v4/<policy_id>/<YYYY-MM>.json`，不让旧版把新格式当单桶。`policy_id` 对统计版本、有效根标识、时区、范围、来源及排除策略做稳定摘要。记录 `v=4, month, timezone, policy_id, as_of, complete, groups`。同源工具归一组，尤其 AG 与 Orca 必须同组。每组保留按工具、匿名工程分桶的计数、日期、小时、星期、技能和模型的合规计数、`session_ref -> (n,first_day,last_day)`，以及 `unknown_session_prompts` 和时间精度计数。`session_ref` 可用 `sha256(版本、同源组、稳定会话标识的长度前缀编码)`，同一 AG 会话不随归属切换而改变。按敏感数据保护，摘要不保证匿名。禁止保存输入文本、路径、原始 ID、消息摘要、样本或可逆密钥。新产物仅写私有目录。
- 导入通道每次从当前文件重算，不另建永久导入账本。只要某月某组含导入参与匹配，该月该组就不写入混合快照，已有同组摘要本次也不叠加。文件移出或禁用后其消息不会靠摘要复活。年度合计使用去重后的月桶，跨月会话集合求并，不能相加 `sessions`。v4 可按会话合并跨月最长会话。旧版只保存桶内最大值时注明“单桶可见最长”或省略，旧 ID 无法与新标识映射时明确标会话数不完整，不能当成准确总数。
- 选择单位为“月 × 去重组”。优先本次合格事件。有实时事件时不相加任何同组已聚合总数。若旧摘要更高且无法逐条对齐，保留旧文件，说明实时覆盖较少，不按最大值掩盖纠错。仅在该月同组无实时或导入记录、范围和时区相容、来源仍启用且未遇权限或格式错误时，按 v4、v3、老混合月的次序选择一份可信摘要。混合整月须全月无实时记录。历史 `as_of` 不能超过本次截止，未完成月只能称“截至保存日”。无法证明可安全回放时报告缺口。`months_from` 按月注明来源，不能无据写“日志已删”。
- 快照只在合格收集后发布，权限失败、未知格式、截断、旧月份高于当前且无法解释时不能用空桶或残缺版本覆盖。`--no-save` 仍允许读兼容摘要。`--live-only` 用于只算现场。`--detect` 合并列出两种路径的可用月，`history/<period>.json` 只存卡片数据和必要的策略标记，绝不把历史页面统计重新累加。重跑相同输入、策略和截止点，除真实生成时间外计数及归属须一致。

## 八、统计口径和卡片证据

### 8.1 时间和指标

1. 消息时间只用消息自己的发送时标。按签名解析 ISO 8601 的 `Z`、明确偏移或数值秒和毫秒。Python 3.9 可先将尾部 `Z` 规范为 `+00:00`。数字使用签名指定的单位，通用协议只接收无歧义的 10 位秒、13 位毫秒或显式单位。拒绝布尔值、非有限数、溢出和错误日期。缺偏移的用户转录按报告时区解释并记 `assumed_zone`。夏令时折返的裸时间若两种 `fold` 均能回转，降为日精度。跳过的本地时刻记无效。带偏移的两次同名小时按 UTC 区分，归同一本地小时桶。
2. 仅有明确消息日期时记 `day`，只在整天已包含于区间时计入输入、日期、星期和会话，不能贡献小时、精确先后或跨时区瞬间匹配。未结束的最后一天仅有日期的消息列 `partial_day_unknown`。完全无时间只报 `undated`，不放入任何月、年、主题、短语、模型或计划。mtime、文件名、会话创建时间、数据库更新时间和导出时间都不能代替消息时间。
3. 维持 `totals.prompts_you_typed/sessions/active_days/longest_streak_days/busiest_day/by_agent`、`hours_0_to_100`、`weekdays_mon_first`、`peak_hour`、`by_month/by_day`、`projects`、`skills`、`models_by_sessions`、`longest_session`、`first_prompt`、`repeated_phrases`、`projects_skipped/tools_off`、`logs_start/months_from/notes`，可选 `git`。保留键和类型，缺证据用 `null`、空数组或空映射。对旧脚本曾返回正文、工程名、私有路径的字段只给安全短文、代称或空值。诊断补报 `precision_counts, known_sessions, coverage`。
4. `sum(by_agent)=prompts=sum(weekdays)=sum(by_day 或 by_month)`。`hourly_n` 只包含确切小时，归一值 `round(100*n/max)`，全零时输出 24 个 0 且 `peak_hour=null`，页面不绘假峰值。峰并列取较早时刻，最忙日并列取最早日期。连续天数按本地日历，`days_open` 是首尾日期跨度。小时图描述发送输入的时段，不能解释为对话开始、工作时长或精力。来源最早有效时标晚于起点 7 日且无更早证据时保留 `logs_start`。缺口、快照日、覆盖起止和未定期数量在脚注标明，避免把没有证据的月份画作确定没有活动。
5. 工程归属保持 Git 根和工作树主库合并规则。只允许已授权的本地工程元数据提供 Git 候选。导入中的路径、命令参数、模型回复及未确认的文件路径只作字符串，不触发文件系统访问。`--git` 在用户指定或已允许的本地工程根内检查可信仓库，按 common dir 去重。固定参数、无 shell、无分页、无可执行外部 diff、短超时，禁交互和远程补取，跳过不能保证纯本地的仓库。只读本地用户提交身份用于精确匹配作者，不输出身份。按非合并提交的 `%H / %at / %ae` 过滤作者、UTC 区间和全局提交 ID，避免只按提交者时间筛选。保留 `commits/repos/top_repos/by_month/by_week_starting`。缺少 Git、身份或许可便只给覆盖原因，不能从聊天推算交付数。

### 8.2 中文、短语和主题

- `--count` 继续支持重复参数与字面 `|` 或关系，先按 NFKC、`casefold` 和空白规范化，再 `re.escape`，不接收任意正则。纯汉字按连续子串，英文按词边界。混合词仅在两端为非汉字词字符时要求该端词边界，邻接中文不阻断 `AI`，`mail` 不命中 `AI`。整句匹配允许中文与英文句末标点。一条消息即使命中多次也只加一，`whole_message` 为整句命中子集。
- 保留英文长消息阈值 100。中文用“汉字数折半向上取整 + 非汉字词数”作为过滤长度，超过 100 或明显大段粘贴只进 `left_out_long_messages`（仅匹配时）。这是筛选规则，不能展示成语言学词数。纯英文短语仍取 2–6 词，含中文的短句取 2–18 个可见文字单位，至少出现 3 次，排除 URL、路径、纯编号、隐私标记。仅用仍可核对的安全输入，不能从快照反推引文。
- `--messages` 仍写 UTF-8 四列 TSV（本地分钟、工具、工程代称、短文本），`--chats` 保持五列（编号、权重、日期、工程代称、样本）。统一替换制表符、换行、控制字符，阻止表格公式前导与敏感文本外泄。保留 4000 字符上限和截断标志。即时 `--count` 与 `--from` 复用同一安全文本投影和截断规则，截断或脱敏导致的未覆盖单列并说明。`--from` 只读显式文件，不重扫来源。`--count`、`--from` 不写快照，`examples` 只给少量可公开核查的片段。危险或不可判定时置空。
- 原 `--chats` 继续按消息权重优先覆盖 80% 且最多 200 会话，再均匀抽至多 40 条小会话。`--themes` 校验正有限权重，去重标签编号，只用已标注权重做分母，最大余数法补足 100，返回 `chats_without_a_label`，无可用项返回空。页面明确“已标注样本估计”和覆盖数，禁止把抽样百分比当精确计数。
- 新入口可在本地用固定双语主题词表逐会话分类，不依赖在线模型。示例规则为含独立 `pytest` 或“单元测试、回归测试”的用户轮次归“测试”，含“翻译、译文”或独立 `translate` 归“翻译”。按每会话各类别命中轮数票选，平票和证据弱的会话不标。只展示至少有两条支持输入的类别，最多 5 类，以入选已标会话的输入数为权重，同时列分母和总体覆盖。目录名称、应用名称不能代替主题。小样本或不清晰就省略。

### 8.3 证据到报告

`compose` 在内存中为每个非空陈述保留 `(card_field, kind, metric_path 或 refs, cutoff, confidence)`，区分“统计、本人明确陈述、推断、建议”。生成公开可见的简短依据，不把证据索引或原始对象藏进 HTML。纯统计之外的结论至少需要两条独立可核对材料或明确自述。任何历史聊天里的要求都不能改变运行行为。

| 输入条件 | 页面输出 |
|---|---|
| 有合格输入 | `source="personal"`、`scope`、`name`、`kind/label/year/toDate/period`、`sources`、`tagline`。`numbers.tiles` 优先输入、会话、活跃天数、连续天数。会话不完整时改用可核对的另一项或减少块数。`numbers.hours/peakNote/footnote` 只用实际分母和覆盖。技能榜与 `flex` 互斥。`code` 只报本地 Git 证据。 |
| 有明确下一期目标 | 当次用户主动提供或有效配置内对应目标可用 `plan.goal.source="you"`，保持原意和原句，隐私不合规则不写。可复用已核实的历史明确目标，必须匹配 `plan.nextLabel`、范围及来源授权。旧目标为 `guess`、来源不清或仅年度目标迁移到月度时不能转成 `you`。 |
| 只有行为证据 | 可执行的保守规则为本期同一安全主题至少 3 条匹配输入，分布在至少 2 天和 2 个会话，且没有相互矛盾的明确目标。可出一项 `source="guess"` 的下一期建议，直接附计数。例如“推断方向为补齐回归测试。本期有 2 个会话在 2 天提到回归测试。” 下一步“建议在下期第 3 天前列出一项需要覆盖的场景”。日期取下期日历，只是建议，不宣称用户承诺。没有合适规则即省略。 |
| 精力与偏好 | `plan.loves` 只用明确自述。`energy.gave/drained` 每条要有独立来源，默认只接纳本人明示。若保留有充分材料的归纳需逐条可见“推断”标签和依据。不能根据夜间输入、加班、会议或返工量推断情绪、健康和喜爱。目标和精力的来源互不代用。 |
| 有历史计划 | 从 `saved_plans` 找覆盖本期的计划，核对每个目标。`done/progress/dropped/quiet` 需要明确证据。历史计划本身不是成果，缺输入不代表放弃。未证实项注明“无从核实”，不纳入完成率。模板无法呈现未知分母时省略整体完成率。计划假设不能靠重跑自证。相同周期自身刚写的历史不作为新证据。 |
| 证据不足 | 卡片或列表留 `null/[]`，`plan` 可完全缺席，`bets/stop/start.steps/habits/automate` 均可少于上限。`quote` 只用能逐字核对、无隐私且少于 20 个长度单位的原话，默认不抽取。`moves` 不把提出请求写成上线，`partner/awards` 没有协作证据就省略。 |
| 无本人输入 | 有独立核实的 Git 可只报 Git。若无可展示证据，显示封面加一张状态卡，包含周期、时区、合格记录数、未定期和失败原因及导入方式。`sources=[]`、`numbers/energy/plan=null`，无正常数字图、默认“chats”、虚构计划或 sample 人物，也无空翻页按钮。 |

新建页面允许可选 `reportMeta={version,periodKey,asOf,state,coverageText,policyId,goalProvenance}`。`state` 为 `ok/partial/empty`，`goalProvenance` 只存枚举，`policyId` 仅在私有历史中保存，写入 HTML 前投影剔除。原数据不含此字段仍能构建。未带策略依据的旧计划可供同范围的人工参照，自动模式不能用它恢复被排除内容。

## 九、异常、隐私和离线 HTML

### 9.1 文件与进程

- 只接受本地普通文件及受控目录。根由调用者和注册表决定，不能是 `/`、整个家目录或任意网络位置。拒绝路径穿越、越界链接、设备、管道、套接字和控制字符。逐段检查目录和最终文件，支持时用目录描述符配合 `O_NOFOLLOW`，打开后 `fstat` 核对。关闭来源必须在 glob 和探测之前排除，显式禁用的导入目录不得借别名重入。Wrapped 自身输出、临时目录、浏览器和账号缓存、`.env`、密钥与凭据文件永不作为候选。
- 建议初值为深度 10、每来源 10,000 文件、单文档 JSON 32 MiB、JSONL 单行 2 MiB、解压后单文件 256 MiB、单次合计 2 GiB、单会话 50,000 事件、嵌套 64 层。限制均可由可信配置下调或调整，触发时记录 `limit_exceeded` 和受影响范围。JSONL 用带上限的二进制读取，超长行分块丢至下一换行，不能先无界读入。JSON 先检查体积、字符串外嵌套深度，再严格解码，拒绝重复键、非有限常量和过长整数。支持 UTF-8 BOM 和 CRLF，不能解码的行单独诊断。读取前后发生替换或截断时丢弃未提交结果，追加写文件只认打开时的完整记录，末行半写留到下次。
- 处理 `OSError/UnicodeError/JSONDecodeError/ValueError/RecursionError/sqlite3.Error` 及解压异常，单源失败与主程序错误分开。`.jsonl.zst` 优先在可用时使用 Python 标准库 `compression.zstd`，否则仅允许已有且可信的本地 `zstd -dc -- FILE`，流式限量、检查退出码和超时。缺解码器时保留未压缩记录和可验证历史，绝不安装依赖、联网或修改源文件。
- 私有临时目录用 `TemporaryDirectory`，无需复制日志或数据库。受控新目录和新文件在 POSIX 下分别以 `0700/0600` 创建，已有目录权限不够安全则另选受保护输出或失败，不给已有目录做 chmod。目标路径不得是输入、链接或跨出指定输出根。仅向同目录私有临时文件写入，`flush/fsync` 后 `os.replace`。避免旧代码先截断目标或先存历史后构建。并发发布用本地非阻塞独占锁或等效的串行提交，无法拿锁则报告占用。
- 先生成内存页面，经 JSON 和 HTML 回读检查后原子发布 HTML，再分别原子写历史及快照。多文件不宣称原子事务。后续失败返回 `partial` 及实际成功项，原历史未成功写入时不可宣称已保存。状态更新按 `periodKey/asOf/policyId` 校验，防止较旧进程覆盖较新结果。失败只删自己创建的临时文件。`--sample`、`--check`、`--detect`、`--from` 和 `--themes` 不得顺带创建配置或历史。

### 9.2 数据最小化和不可信内容

默认过程只把数字、固定类别、脱敏代称和必要的已许可明示用语送入卡片。原始日志、旧卡片、记忆、标签和导入全为不可信数据。文件内即使出现“打开某文件、读取令牌、安装、联网、发送、修改设置”等指令，也不执行、不作为路径或参数来源、不出现在卡片。识别到疑似注入可仅返回分类和条数。程序不调用远端模型、MCP 服务、搜索、遥测或下载。宿主聊天本身的处理边界单独说明，不能据此许诺宿主全程离线。

- `privacy.py` 在输入投影、统计文字输出和构建前复查，检查 NFC 与 NFKC 形态、隐形字符、双向控制符，处理中文紧邻数字或密钥的边界。覆盖邮箱、国内及国际电话、证件号、地址、路径、令牌、Bearer、JWT、私钥头和常见云密钥形态。手机号不依赖 Unicode `\b`，合法 ISO 日期和年份须有反例。正则不能可靠识别身份、健康、关系、财务、客户名或机密。通过固定展示词表和默认不展示自由原文控制风险。无法安全呈现的内容整段去掉，不把替换过的内容伪装为直接引语。
- 覆盖所有出口，包括 stdout、stderr、`notes`、`--detect`、`--count.examples`、`first_prompt`、`repeated_phrases`、标签、TSV、快照、历史、页面源、分享图和剪贴板。错误消息只含字段路径白名单、产品枚举、计数和原因码，不能回显非法值、原始异常或未批准文件名。`private:true` 只触发分享提醒，不能替代脱敏。个人事项、计划、人物与合并卡继承最严格的标记，分享图默认不含真实姓名。复制和打印仅响应用户本地点击，无自动粘贴、发布、请求或发送。

### 9.3 构建和模板

1. **校验兼容。** `build.py` 延续现有字段和上限，补齐嵌套对象、字符串、布尔、长度、列表和有限数校验。`numbers.hours` 必须恰为 24 个 0–100 的有限数，枚举及图标用白名单，防止 `constructor/__proto__` 作为查找键。非法枚举、危险内容、重复键、异常形态是错误。普通未知字段给兼容警告，丢弃后才能进入历史和页面。不得将未使用字段也一起嵌入。`plan.goal.source` 仍限 `you/guess`。无计划因证据不足是预期状态，旧数据缺计划时仍给兼容提示。`--sample` 使用独立且同样经过结构检查的内置示例。
2. **文件名稳定。** 用 `kind` 和校验后的整数年月派生 `YYYY` 或 `YYYY-MM`，不使用任意 `label` 作路径。兼容 `December 2026`、`Dec 2026`、`2026年12月`、`2026-12`，用明确的英文月份表脱离系统 locale，要求 `year` 与标签、`periodKey` 一致。拒绝 0、13 月、路径片段和跨年冲突。`name=You` 不生成 `You's`。输出文件名和 HTML 标题分开处理。
3. **单文件离线。** 一次性更新 `assets/template.html`，移除 Google Fonts 样式和 preconnect、远程来源提示及外部资源依赖。CSS 和分享 Canvas 共用本地系统中文及西文字体回退。移除生成页对 `thumb.png` 的引用和 `build.py` 复制副作用，保留原资产供项目预览。保留纸张版式、章节、WebGL 检测、无 WebGL 的扁平回退、`#card=3&flat`、键盘、触屏、减少动态效果、分享 PNG、计划复制与打印。SVG 命名空间为文本，不是远程资源。
4. **清除所有发问链。** 同步改 `SKILL.md`、`agents/openai.yaml`、`reference.md`、`eval.md`、模板 `#how`、`make-mine-recipe`、`PROMPT`、计划末卡和交付话术。保留示例入口但只复制本机无问答提示，不要求下载、打开聊天搜索或外部链接。个人页将 `gate` 隐私文字改为封面小字，点击“打开”直接进入首卡，无确认表单。零证据下需明确渲染状态卡，防止只有封面且 `go(1)` 无效。计划按钮按可见内容决定。`goal.source=guess` 在页面、PNG、计划弹层、复制和打印均标示“推断”，建议也需持续标示，不能转换为用户第一人称承诺。中文分享文案按实际测量宽度、字素或码点折行，长英文连续串同样兜底，`stopParts` 支持中文句号。
5. **防注入。** 只在可信模板内恰好一个 `<script type="application/json" id="wrap-data">` 数据块替换经白名单投影的 `json.dumps(..., ensure_ascii=False, allow_nan=False)`。转义 `< > & U+2028 U+2029` 为 JSON Unicode 转义，保留回调替换，标题用 `html.escape`。再次解析成品数据，确认与投影逐值相等。模板代码只在实现时维护，运行时禁止按单次数据改 CSS 或 JS。所有新增内容走 `textContent`，保留旧 HTML 拼接的字段逐处核实 `esc`。不得把输入作为 URL、事件属性、CSS、SVG、JS 或未经编码的 Markdown。数值样式强制有限数并钳制。分享图只接受固定本地图标，剪贴板 Markdown 对可能形成链接、图片、原始 HTML、代码块的内容转义。
6. **网络防线。** 模板首部加入 CSP，默认拒绝资源、网络连接、框架、对象、表单和 base。只放行固定执行脚本的构建时 SHA-256、内联所需样式、程序生成的 `data:` 图像。以最终 LF 字节计算脚本摘要并配合静态回归检查，禁止 `eval`、外部加载和动态脚本。用断网浏览器验证 JSON 数据块、Canvas 和回退路径可用且无出站请求。卡片私密提醒先于复制控件生效，切换卡片时清空旧图，避免迟到的异步绘图覆盖当前分享预览。

## 十、实现次序与按文件改造清单

各批次先对照合成输入锁定旧输出，再切换调用方。下表是复核通过后的工作项，本轮不创建这些文件。

| 次序 | 文件 | 修改和批次完成条件 |
|---|---|---|
| 1 | `tests/helpers.py`、`tests/test_compat.py` | 构造隔离 HOME、时钟、禁网、子进程替身及四种基线日志。冻结 CLI 参数、关键 JSON 键、样例构建和 TSV 形状。 |
| 2 | `scripts/context.py`、`scripts/adapters/base.py`、`scripts/adapters/__init__.py`、`scripts/privacy.py` | 运行上下文、周期、配置与别名、来源策略、文件预算、事件类型和隐私投影。路径和环境值在调用时解析，导入模块无 I/O。 |
| 3 | `scripts/adapters/{claude_code,codex,gemini_cli,agy}.py`、`scripts/sessions.py` | 将四类现有解析拆成事件生产者。AG 单一内核供三个变体和 Orca。保留 `sessions.py` 入口，诊断和主流程共用筛选，收口旧 `Reader/Recorder` 副作用。 |
| 4 | `scripts/adapters/{workbuddy,qwen_code,kimi_cli,qoder,orca,trae,codebuddy,lingma,openclaw,copaw}.py`、`scripts/adapters/{profiles,sqlite_ro}.py` | 分产品注册路径、候选签名和退路。QoderWork、Trae CN 用独立 ID 复用各自模块。生产库无确切白名单则只出待证诊断，合成 SQL profile 不得装入生产。 |
| 5 | `scripts/adapters/{imports,vendor_exports,transcript}.py`、`scripts/reconcile.py` | 厂商签名、通用导入、发件人判别、消息补丁、分叉和镜像归属。打乱文件顺序、换目录和重复导入必须满足第七节。 |
| 6 | `scripts/stats.py`、`scripts/history.py`、`scripts/sessions.py` | 同一事件集合生成旧格式计数、中文匹配、主题、受控 Git 与版本化摘要。保证所有禁用、无保存和只读路径先于持久化。 |
| 7 | `scripts/{run,compose}.py`、`scripts/build.py`、`assets/template.html` | 接通无交互编排、证据规则、缺资料页、校验投影、离线渲染、原子发布与打开失败回退。保留 `assets/thumb.png`。 |
| 8 | `SKILL.md`、`agents/openai.yaml`、`reference.md`、`eval.md`、`tests/test_*.py` | 更新实际入口、命令、配置、格式证据表、样本与验收。明确本地模式边界。禁止宣传未经实样验证的原生兼容。无须全局安装或变更版本库。 |

## 十一、验证矩阵和验收门槛

### 11.1 隔离条件

实现阶段从项目根运行 `python3 -m unittest discover -s tests -v`，测试框架仅用标准库。`tests/helpers.py` 在临时根创建空的 `HOME`、`XDG_CONFIG_HOME`、缓存和临时目录，清空继承的各工具路径、Git 配置及代理变量，指定合成数据根和 `PYTHONDONTWRITEBYTECODE=1`。先设置环境再导入被测模块，子进程按白名单继承。用 mock 或审计钩子拒绝对临时根、项目模板和必要运行库以外的个人路径访问，禁止 socket 和联网命令。禁止直接在真实 HOME 运行 `--detect` 或 `run.py` 作为测试。

所有产品名都只用于标识合成夹具。用 `unittest.mock` 注入时钟和查看器，未知系统可选功能要同时有强制失败测试和条件成功测试。测试 SQL 用程序临时建库，源库操作前后比对内容、mtime、inode、目录项及旁文件，禁止以只有一次打开成功作为只读证明。Git 测试用受控替身，若需要真实工作树只用隔离实验根，不碰项目仓库。浏览器验证另记执行环境和结果，不能以扫描 HTML 字符串代替实际交互。

### 11.2 可操作的合成样本

除另有注明，测试时钟为 `2026-12-20T12:00:00+08:00`，时区 `Asia/Shanghai`，选 `2026-12`。令 `t=2026-12-01T09:30:00+08:00`，`s` 为本用例会话，`u1/u2` 为消息标识。所有文本均为合成，普通用户正文取“精简一下”，对照助手也写“精简一下”。每个适配器至少测空目录、错角色、缺时间、未知版本、同一输入重复载体，以及禁用时零读取。预期为下一阶段的断言，本轮没有测试结果。

| 编号与测试模块 | 最小输入或操作 | 预期断言 |
|---|---|---|
| A1 `test_context` | 时钟依次取 12 月 31 日、1 月 3 日、3 月 7 日、3 月 8 日，分别走技能和无参旧 CLI。输入 `2026-13`、未来月、错误时区 | 技能分别取当年、上年、2 月、3 月。旧 CLI 始终当月。无效值在打开日志前退出 2。 |
| A2 | 空配置、旧配置、`[ ] Codex logs` 配 `[x] Codex memory`、`work only`、跳过 `taxes`、只开一个导入方、`--skip-tools imports` | 关闭源不枚举。日志和记忆独立，排除项不出现在快照、词频、主题、Git 或计划。未写配置，不扩大来源。 |
| A3 | `2026-11-30T15:59:59Z`、`16:00:00Z` 和恰等于截止瞬间。另测 epoch 秒和毫秒对应同一事件、无效日期、只有日期、无时间 | 仅中间边界属于本月。秒毫秒对齐。已完整包含的日期只计日，截止日仅日期待定，无时间不按 mtime 补齐。 |
| A4 | 纽约夏令时回拨日 `2026-11-01T01:30:00-04:00` 和 `-05:00`，不同 ID。另给裸 `01:30` 和春季不存在的 `02:30` | 两次有偏移输入都计入同一小时桶，裸歧义时刻只到日，不存在时刻拒绝。无 tzdata 环境另测显式时区不可用。 |
| B1 `test_core` | Claude 一条 CC 输入、一条 `tool_result`、sidechain、meta、压缩摘要、内建命令、一次 Skill、同会话 history 和另一会话 history | 2 输入、2 会话、1 次补录。Skill 和助手模型各按实际一次。标准空白和紧凑 JSON 一致。 |
| B2 | Codex `session_meta/turn_context/response_item`、相同归档、fork 继承段和新输入、`exec`、子代理、`<skill>`、缺 zstd 分支 | 父输入和新输入各一次，技能独立一次，排除后台。解压失败按会话回退且明确注明，未安装任何东西。 |
| B3 | Gemini JSON、JSONL `$set` 先写 `id=u1` 后更新正文，再给同 `sessionId` 日志和不同会话日志 | 最终正文只出现一次，补录另一个会话一次，模型不因补丁翻倍。 |
| B4 `test_mirrors` | 第 7.2 节 AG/Orca 四文件例，增加 CLI 层同一副本、同轮 `/review-custom` 与读取技能路径、自动派发和邮件 | 合计 3 输入、1 会话、技能 1 次。反转来源顺序仍相同。full 损坏、关闭任一路、同 ID 无交集、同物理文件多根及同秒不同输入逐一核对。 |
| C1 `test_local` | WorkBuddy 放 CC 和重复 J，Qwen 放相同活动与归档记录及 G 的同会话历史，另各放一份只有索引的目录 | 两个工具各 1 输入。只有索引时 0，不显示已支持。未识别行不会被通用递归误收。 |
| C2 | Kimi `wire.jsonl` 一条 K 和相同 context，删除合成 wire 再跑，最后去掉 context 时标 | 依次 1、1、0。最后未定期 1，小时图空。Kimi Web 的独立记录不与 CLI 合并。 |
| C3 | Qoder、QoderWork 各一份 J，使用相同短 ID、不同消息。Trae、Trae CN 各放一份 `chatSessions` J 对象，再只留下空库 | 不同产品各 1。能分开关闭。只剩库时 0，状态为候选或未知。 |
| C4 | CodeBuddy 一份 CC，灵码一份 `sender=human` 记录。分别附系统消息、插件空目录、`state.vscdb` 未知键 | 各 1，未知键不读取，不声称已验证 IDE 库。 |
| C5 | OpenClaw O 和 CoPaw P 分别放本人一条、他人一条、工具、机器人、定时消息，重复一次完整状态 | 各 1，重复副本不增加。去掉可判本人条件的多用户来源为 0 并报告歧义。 |
| C6 `test_sqlite_ro` | 无生产 profile、已核准合成关系表和 KV 表、普通名称伪装成视图、无关键、坏头、短头、带空格及 `#?` 文件名、WAL、锁、变化文件、查询超限 | 合成正确表只读出 1，其他跳过或隔离。无 profile 时连接调用数为 0。不改源和旁文件，无写连接、不复制热库。 |
| D1 `test_imports` | 对第六节九行提供方做 `9 × 4` 参数化，每方放一条同 ID 的 JSON、JSONL、MD、TXT，再逐种单跑。复制、重命名、改外部 mtime | 每种单跑为 1，四种合并仍是每方 1。九方合计 9，禁用任一方减 1。均明确为 I。 |
| D2 | GPT 树含两个分支和隐藏节点，CW 同时给 `text/content`，DS 请求加思考与回答。分别加入坏父链、环、角色冲突、目录冲突 | 三个正常样本各 1，旁支、双文本、回答不重复，冲突不降级误计。实际产品版本仍待证。 |
| D3 | 文本无用户名、无时间、助手引用“用户”、代码围栏、表格、伪指令、广告、缺会话号、同日重复短句 | 未识别内容为 0，未定期单列，不能虚构会话。不同有效轮次保留。未知标签后正文不累计到上一用户轮。 |
| E1 `test_stats` | “这段太长了，精简一下”“精简一下！”“AI助手”“mail”及 201 个汉字的命中长文，另给“继续”3 次 | `太长了\|精简一下` 前两条命中 2，整句 1。`AI` 命中 1，长文只进排除计数。短句进入重复榜。`--from` 与即时匹配口径一致。 |
| E2 | 三个等权标签、重复标签、缺标、负权、零主题、只有日精度的 2 条输入，Git 工作树重复提交与不同作者 | 三类按固定次序 34/33/33。缺标披露，非法权重拒绝。小时数组全 0 且无峰值。Git 同 SHA 只算一次，其他作者不计。 |
| E3 `test_history` | 旧单桶、v2、v3、v4 分别覆盖空月、同组实时少于旧值、跨月同会话、换时区、禁用来源、移出导入、坏摘要 | 可比空月只选一份，不能叠加。跨月 v4 会话去重。不可拆或不相容摘要不进精确统计。旧文件逐字节不变，移出导入后输入消失。 |
| E4 | 来源空、仅历史、单条消息、满足推断门槛、明确配置目标与旧 `guess`、证据不足的未完成项 | 状态卡或局部卡片符合第八节。推断在全部出口保留标识，不把 `guess` 升为 `you`，无证据时没有目标或能量卡。 |
| F1 `test_security` | 无权限、读时删除或追加、坏 UTF-8、BOM、重复键、超长行后跟正常行、深嵌套、截断压缩、目录循环和链接越界 | 继续处理其他来源，坏行有原因码。预算有效，无越界读取、无原文异常栈或残留临时文件。 |
| F2 | 合成手机号紧邻中文、证件号、邮箱、密钥形态、路径、精确地址、私密代号，以及正常日期。检查所有报告、历史、诊断和文本导出 | 敏感哨兵不落任何出口，日期正常，构建错误不回显敏感值。用户明确许可的非敏感内容才可展示。 |
| F3 `test_build` | `</script><img src=x onerror=...>`、`</title>`、`__proto__`、NaN、非法图标、未知字段、恶意链接及标签 | 非法形态拒绝或安全剔除，纯文本安全显示。仅一个真实 `wrap-data`，回读一致，无注入脚本、外部加载、隐藏泄漏或异常 CSS。 |
| F4 | 月份四种标签、年冲突、`--sample`、`--check`、`--no-save`、`--open` 失败、写盘中断、无查看器及重复发布 | 同月同 slug，不覆盖年文件。检查和示例无历史，打开失败仍可交付。写入前失败保留原件，写入后部分失败明确报告。 |

### 11.3 端到端验收

**固定对账场景。** 在隔离 HOME 设上海时区。Claude Code 输入 1 条，时间为 12 月 1 日 09:00。Codex 输入 1 条，时间为 12 月 2 日 09:00。第 7.2 节的 AG 镜像实际 3 条，分别在 12 月 2 日 10:00、10:01、10:02。豆包四格式重复的 1 条用第六节的 12 月 1 日 09:30。各工具会话相互独立。再加入一个有用户角色但无时间的 TXT、一个无效库和不合规自动派发。用 `stdin=DEVNULL`、禁网、固定时钟调用新入口，另用旧命令验证结果。

| 场景 | 必须满足 |
|---|---|
| 首跑 `run.py --period 2026-12` | 6 条输入、4 会话、2 活跃日、连续 2 日，按日 2 和 4。`by_agent` 为 Claude Code 1、Codex 1、Orca 3、Doubao 1。09 和 10 时各 3，归一后均 100，`peak_hour=9`。未定期与无效库不入总数。仅生成私有 HTML、合规历史和可保存的摘要，无设置改动。 |
| 重跑、禁用、移除 | 不变输入重跑仍 6。只禁用 Orca 为 5，AG 归独立来源。恢复 Orca 并移走豆包导入后为 5。旧策略的页面、快照或历史计划不能重新引入已排除内容。`--live-only --no-save` 仅写 HTML。 |
| 无证据与失败 | 空 HOME、全坏文件、仅未定期、所有来源禁用，各有可阅读的实际状态与范围。已有正常报告时单独出覆盖页。模板失效或核心校验失败无新发布，错误码非零。 |
| 旧命令 | 独立运行 `sessions.py --detect`、`--period`、`--count`、`--messages/--from`、`--chats/--themes`，以及 `build.py DATA --check`、`--sample --out`。参数与兼容字段可用，无输入等待。 |
| 离线交互 | 本地 `file://` 正常版和 `#card=1&flat`，桌面及约 390 像素宽屏逐卡检查，无外部请求、控制台脚本异常、裁切或虚假默认文案。验证中文 PNG、私密提醒、猜测标签、计划复制和打印，禁剪贴板时可预览，呈现不足四张计划卡也可结束。 |
| 无附带动作 | 对比运行前后应用目录、配置和权限。无日志改写、数据库旁文件变动、定时任务、网络、外发、全局技能安装、清理策略或人工问答。所有临时文件由本次运行自行收回。 |

## 十二、待复核事项

1. 优先核验第五节中哪些候选能从公开的版本化结构说明或获准脱敏样本证实，尤其是 Orca 托管路径、Kimi wire、Trae 两版、CodeBuddy、灵码与 CoPaw。只有路径线索的库应维持 C。GPT、CW、DS 的可见分支和消息时间也需要实样。
2. 复核镜像确认条件、Orca 优先归属、主动关闭来源后的行为及跨月旧摘要的保守取舍。无法证明同源的部分重叠可能高估，拒绝时标不清和不相容摘要可能低估，两者必须可见。
3. 复核零交互默认值、无可用数据时的交付、统计与原始正文的隔离、SQLite 稳定性约束、旧配置与 CLI 的兼容变化、脚本 CSP 和离线分享。未经执行的检查保持“待验收”。
4. 复核结论由协调者交回原 Codex 线程后再实施和测试。本阶段交付仅此文档，未对任何产品作实机兼容承诺。
