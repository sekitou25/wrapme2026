# 本地 Wrapped 第三阶段实现与验收

2026-12-31，在项目根目录完成实现。保留[首版方案](TECHNICAL_DESIGN.md)和 [Codex 设计记录](TECHNICAL_DESIGN_CODEX.md)。本页记录复核后的决定和实测，覆盖设计稿中不一致的假设。没有安装全局技能、改动用户设置、发布或读取真实会话。直接打开[离线示例](../examples/wrapped-demo.html)即可查看完整效果。

## 交付入口

从项目根运行。第一条只显示配置范围，第二条供用户在允许本地采集时运行。验证本轮实现时仅使用隔离合成环境。

```sh
python3 skills/wrapped/scripts/run.py --settings
python3 skills/wrapped/scripts/run.py --period 2026-12 --timezone Asia/Shanghai
python3 -BS -m unittest discover -s tests -v
python3 -BS tests/make_example.py
node tests/browser-smoke.cjs
```

Python 入口无第三方包依赖。最后一项为独立的浏览器验收工具，在已装 Node 与 Chrome 的环境下运行。默认使用 macOS Chrome 可执行文件，其他环境可指定 `CHROME_BIN`。脚本创建临时用户配置，使用本机调试管道、浏览器离线模式、禁用后台网络与远端解析，不监听 HTTP 服务。

[技能说明](../skills/wrapped/SKILL.md)和[工具支持表、完整路径、参数、配置、四种导入样例](../skills/wrapped/reference.md)是操作依据。`run.py` 自动生成卡片，`sessions.py` 保留旧统计命令，`build.py` 接收独立卡片 JSON。三者在输出阶段共用相同规则。默认报告位于 `~/wrapped/wrapped-<周期>.html`。成功返回本次输出路径、状态、实际计划卡数和覆盖说明。没有计划、历史或有效记录也能静默结束。

## 11 条复核意见逐项处理

测试名可在 `tests/test_pipeline.py`、`tests/test_sources.py` 和 `tests/test_integrity.py` 直接查找。

| 序号 | 最终实现与取舍 | 核对方式 |
|---|---|---|
| 1 | 保留技能和离线命令双入口。技能可通过 `run.py --data-out` 和 `build.py --check` 在同一授权范围内本地增强。首跑不写配置，保留有数字依据的活跃日、来源、会话主题和下一期建议。目标有明确配置时用 `you`，至少 3 条、2 日、2 会话且主题独占领先时才生成 `guess`。无证据不写人物或精力。无清理、定时、欢迎或确认流程。 | `test_question_free_surfaces`、`test_explicit_goal_uses_current_settings`、`test_empty_and_protect_old_report`、`test_exact_scenario_and_switches` |
| 2 | 月桶目录按时区、工作范围、排除项和本人归属规则隔离。根路径摘要与数据库许可放在对应组。工具开关在读时裁剪，AG/Orca 共组且以实际启用成员作为组签名。范围改变会保守略过不可拆的旧数据。`--detect` 和实际复用共用兼容性检查。旧摘要只读，旧短语和预览永不回放。导入参与组不新增混合快照。 | `test_switch_other_tool_after_expiry`、`test_legacy_compatibility_and_no_migration`、`test_mirrors_expired_and_disabled`、`test_scope_recheck_and_partial_asof`、`test_bad_v4_and_expired_input` |
| 3 | `--sqlite` 接受已登记本地根，`WRAPPED_SQLITE_DIR` 允许明确的静态文件。仅普通表和已知键，`mode=ro&cache=private`、只读查询、禁信任 schema、内存临时表、锁超时和预算。检查文件标识、元数据及旁文件。并行拷贝 db、wal、shm 无法证明一致，当前对 WAL 及旁文件一律跳过。无写连接，不绕过锁，不删除源旁文件。已验证的是两个合成契约，厂商库仍为 C。 | `test_real_read_only_query` 实测源目录文件集合、字节、mtime、inode 不变。另见 `test_all_static_root_profiles`、`test_wal_lock_and_header`、`test_unsafe_view_and_unknown_key`、`test_uri_specials_and_opt_in_root` |
| 4 | 以静态递归字段和枚举白名单投影，入页前移除策略摘要。对 HTML 敏感字符和 Unicode 行分隔符转义并解析回读。脚本与样式元素按 LF 字节计算 SHA-256。脚本只批准精确摘要。样式属性支持现有动态图表，旧浏览器有内联样式回退。默认拒绝网络。封面按钮、向右方向键和左滑都进入首卡，可返回封面。未核实及静默事项不入完成率分母。 | `test_csp_and_injection`、`test_validation_and_viewer`、`test_previous_user_plan_and_unknown`、浏览器验收 |
| 5 | `step_index` 不参与事件身份。先按同源会话、事件类型和明确消息 ID 核对，无 ID 时以 UTC 瞬间或日期、正文摘要、出现次数在不同文件间一对一配对。同会话 AG 镜像仅接受与主记录直接重叠的副本。无交集选择可核对的一侧，给 `ambiguous_mirror`，可能少计。 | `test_exact_scenario_and_switches` 的四个文件使用不同位置编号。另见 `test_ag_no_mid_and_invalid_full`、`test_ambiguous_mirror_and_duplicate_positions`、`test_mirror_override_and_duplicate_hardlink`、`test_same_instant_and_automation` |
| 6 | 每次调用重新解析 `WRAPPED_<ID>_ROOT`、工具专属变量及 macOS、Windows、Linux 根，包括 `ORCA_DATA_DIR`、`APPDATA`、`LOCALAPPDATA`、`XDG_CONFIG_HOME`、`XDG_DATA_HOME`。明确根取代默认根，不扩展扫描。 | `test_platform_roots` 和来源用例。实际运行环境为 macOS，Windows、Linux 仅模拟路径规则 |
| 7 | Claude、Gemini 只取不超过 64 KiB 的设置文件中的类型正确的保留字段，并在有贡献时给脚注。当前未排除的工程可在统计 stdout 返回安全末段，月摘要使用摘要别名。过期天数不等同日志实际覆盖。 | `test_retention_bounded_and_readonly`、`test_config_off_and_project_scope`、`test_shrinking_data_and_forbidden_preview` |
| 8 | 本地来源均有独立记忆候选，包括 `~/.orca/bots/*/MEMORY.md`、`SOUL.md` 和分层 memory、rules。明确授权才在 `--detect` 列文件名。有工程排除或仅工作范围时禁用列举。记忆内容不计输入。 | `test_detection_and_memory_separation`、`test_config_off_and_project_scope` |
| 9 | 路径检测关注绝对、盘符和家目录，保留 CI/CD。身份证含生日及校验位校验。对 TSV 做公式前缀防护、换行、反斜杠和制表符成对转义。附属 `.scope.json` 保存范围及内容摘要，旧 TSV 在受限制范围内不可回放。该摘要用于防误用，不提供防恶意篡改的认证。 | `test_identity_checks`、`test_chinese_and_tsv`、`test_prior_tsv_filter_and_integrity`、`test_sensitive_egress` |
| 10 | 文本时分补秒，`[id=…]` 可选。明确整组日期且所有带时标消息含助手都不矛盾时才能给缺时标的输入按日归期。日期精度不进小时统计。无会话号时只折叠完整相同的有序记录，部分重合保留并标可能重复。 | `test_text_header_scope_and_roles`、`test_assistant_date_conflict_and_import_exclusion`、`test_transcript_without_session_id`、`test_provider_by_format_matrix` |
| 11 | 裸 `kimi`、`claude` 与未识别的工具参数在发现前返回 2。别名目录 `imports/kimi` 固定为 Web。首个瞬间的空区间允许 `end=None`。月份标签接受中文、英文、ISO，拒绝错年、月份越界或混合标签。 | `test_bad_args`、`test_exact_empty_boundary`、`test_label_whitelist`、`test_auto_and_aliases` |

## 数据流和边界

1. `Context` 只读已有设置，固定一次 UTC 截止和时区。`adapters/discovery.py` 只枚举明列路径。`records.py`、`imports.py`、`sqlite_ro.py` 输出候选输入和关联事件。内容不触发命令、链接、附件读取或扩大权限。
2. `Collector.scan()` 在来源允许、角色、目录、时间、自动化和文件稳定性检查后，按会话和镜像去重。`selected` 供数字、主题、预览和导出使用。不能按工具名、相近日期或单一短句跨产品折叠。敏感正文可贡献次数，不进入预览。文件变化和权限异常只给原因码。
3. `History.combine()` 按月和来源组选现场或安全旧摘要。年度会话集合取并集。现场数变少时保留旧文件并明示缺口。旧 v1/v2/v3 无可靠时区或无法裁剪时不并入统计。v4 复用的月内摘要标注其截止日。`--no-save` 禁写历史，`--live-only` 只用现场数据作为证据。报告历史只复用同策略的本人目标。
4. `sessions.summarize()` 输出兼容统计和覆盖诊断。`run.compose()` 只生成有依据的卡片。`build.validate()/publish()` 校验后写私有 HTML，再写卡片历史。`History.commit()` 单独保存允许的月桶。HTML 写失败保留原成品，摘要或查看器失败给警告。系统无可比时区时不复用月快照。
5. 单行上限 2 MiB，结构化文件一般上限 32 MiB，本地 JSONL 读入预算 256 MiB，候选总预算 2 GiB，运行内事件上限 25 万，保留文本预算 128 MiB。超限按文件降级。不能保证任意规模、变体和加密数据均可读取。

## 实测结果

在 Python 3.9.6 上 **60 项通过，0 项失败，0 项跳过**。所有数据均为项目内临时生成。测试隔离 HOME、XDG、环境变量、临时目录，真实 CLI 子进程使用空标准输入和审计钩子拦截套接字、额外进程和越界数据读写。通过模拟故障核对坏行、读取中变化、拒绝权限、写入中断和查看器不可用。Git 只测试受控模拟输出，未创建真实仓库。

`tests/helpers.py` 的标准情景选 `2026-12`、`Asia/Shanghai`。单元测试使用 `2026-12-20T12:00:00+08:00` 固定时钟。另在独立子进程运行脚本并读取 TSV，得到下表。标准情景另含一条缺时间导入及未知库，所以 `status=partial`。交付示例用相同有效记录，去掉这两个故障样本并显式标记合成。

| 操作 | 输入 | 会话 | 来源拆分 | 峰值 |
|---|---:|---:|---|---|
| 首跑 | 6 | 4 | Claude Code 1、Codex 1、Orca 3、豆包 1 | 09 时，09 和 10 时各 3 |
| 同输入重跑 | 6 | 4 | 与首跑一致，导入四份计一次 | 09 时 |
| 关闭 Orca | 5 | 4 | Claude Code 1、Codex 1、Antigravity 2、豆包 1 | 09 时 |
| 恢复 Orca，移出豆包 | 5 | 3 | Claude Code 1、Codex 1、Orca 3 | 10 时 |

两天分别 2、4 条，连续 2 个活跃日。合成示例共 9 张卡，其中 3 张为推断计划。另测九种导入方各四种格式，逐种读取合计 9，四格式合并仍为 9。关闭豆包后为 8，关闭导入后为 0。16 个本地 ID 的通用导入逐一验证。旧摘要失去现场日志后仍可按启用组复用。无法判定的镜像旧归属在切换后隔离。上海月界、纽约回拨与跳时、中文词界、敏感文本、脚本注入和原文件保护均有断言。

独立无头 Chrome 验收通过。1280 × 800 和 390 × 844 两个视口均完整遍历 9 张卡，覆盖方向键、返回封面、触摸指针左滑、关闭按钮、私密提示、1080 像素宽 PNG 预览、计划弹层、页面溢出与 CSP。另核对空数据、仅精力记录、一个完成加一个未核实目标时分母为 1。外部 HTTP、HTTPS、WebSocket 请求记录为零，未见运行时错误。未实际操作操作系统剪贴板、打印、用户默认浏览器或真实手机。

## 未验证项和保守选择

- 原四类工具为既有代码契约。新增本地读取、Orca 的 AG 托管结构、AG full、ChatGPT Web、Claude Web、DeepSeek 原始导出均仅在合成结构下通过。其他 Web/App 仅有统一导入。真实版本兼容性须有获准脱敏样本再确认，查看[逐项等级](../skills/wrapped/reference.md)。
- SQLite 真实产品内部键和表未确认。WAL、热库、锁、损坏、未知格式或保护不可用时直接转为导入。不会尝试恢复缓存、解密、稽查账号或更改应用配置。
- 主动授权的 Git 需要工作根和本地作者。未实际测试 Git 可执行文件访问仓库、压缩归档解码成功路径或其他操作系统。关闭项、排除项及证据不足会缩小覆盖，可能少计。无会话号的部分重合文本也可能多计。
- TSV、历史 JSON 和 HTML 是本机敏感文件。规则不能识别所有私人代号和上下文，分享前仍应检查所选卡片。示例与测试不包含真实个人记录。

## 交付文件清单

以下列出本阶段新增或修改的文件路径，均相对于项目根目录。原版 `docs/TECHNICAL_DESIGN.md` 与 `assets/thumb.png` 保持原样。

- `README.md`
- `docs/TECHNICAL_DESIGN_CODEX.md`
- `docs/IMPLEMENTATION_REVIEW.md`
- `examples/wrapped-demo.html`
- `skills/wrapped/SKILL.md`
- `skills/wrapped/agents/openai.yaml`
- `skills/wrapped/assets/template.html`
- `skills/wrapped/eval.md`
- `skills/wrapped/reference.md`
- `skills/wrapped/scripts/adapters/__init__.py`
- `skills/wrapped/scripts/adapters/discovery.py`
- `skills/wrapped/scripts/adapters/imports.py`
- `skills/wrapped/scripts/adapters/records.py`
- `skills/wrapped/scripts/adapters/sqlite_ro.py`
- `skills/wrapped/scripts/build.py`
- `skills/wrapped/scripts/context.py`
- `skills/wrapped/scripts/history.py`
- `skills/wrapped/scripts/pipeline.py`
- `skills/wrapped/scripts/run.py`
- `skills/wrapped/scripts/sessions.py`
- `skills/wrapped/scripts/statistics_io.py`
- `skills/wrapped/scripts/support.py`
- `tests/browser-smoke.cjs`
- `tests/helpers.py`
- `tests/isolated_cli.py`
- `tests/make_example.py`
- `tests/test_integrity.py`
- `tests/test_pipeline.py`
- `tests/test_sources.py`
