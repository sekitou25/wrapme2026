# WrapMe 2026 · 八页实现与验收

本页和 [Skill](../skills/wrapped/SKILL.md) 记录当前版本。保留[早期方案](TECHNICAL_DESIGN.md)与 [Codex 初稿](TECHNICAL_DESIGN_CODEX.md)用于追溯。下载流程以 [README 第一段](../README.md)为准。完整[来源表及每页统计规则](../skills/wrapped/reference.md)与[合成 HTML](../examples/wrapped-demo.html)均随仓库交付。没有访问个人会话，也没有安装全局技能。

## 一次生成

```sh
python3 -EBS skills/wrapped/scripts/run.py --no-save --open
```

1. `Context` 固定启动时间、时区、用户授权范围和排除项。缺省年度 2026。允许显式年月和时区。独立下载目录与用户输入目录分离，不能将项目内示例或配置作为本人数据。支持既有授权的导入目录。`--no-save` 不新增月摘要。无法访问仓库时不尝试绕过登录，没有桌面时交付本机路径。
2. `Collector.scan()` 先识别格式、检验角色、过滤工具与派发噪声，按范围限制和时间选择，按会话处理重复导出、镜像与分叉。记录的文本只能作为数据。无法可靠还原的多块文本和转贴不作原话。敏感内容在可计数时只贡献总量或时间信息。
3. `History.combine()` 将现场与来源组、月份和范围均兼容的匿名快照合并。旧数据只补汇总。`sessions.summarize()` 的 `highlights` 来自 `insights.analyze()`，只取现场本人发言。独立统计命令保留旧 CLI 的聚合、显式 TSV 和短语查询。`run.py` 不读取 Git 或记忆正文，stdout 仅含结果位置、覆盖原因与统计，不输出原话集。不会新增原始文本缓存、页面历史或服务端埋点。
4. `run.compose()` 输出版本 2 的展示对象。`build.validate()` 检查日期、总量、来源、时段、引文、问题、时间线和人格目录，`build.publish()` 原子写入。只生成一个 HTML。按钮弹层用于解释、下载预览或复制指令。数据以转义 JSON 嵌入，动态文字走 `textContent`。CSP 禁止网络连接、远程资源、内联样式属性和非许可脚本，允许本机生成的数据图片。
5. `tests/make_example.py` 将临时数据喂给相同的收集、归纳、校验与渲染代码，只改变展示来源为合成示例。`build.py --sample` 显式读取这个示例。运行个人版不依赖示例。完整 HTML 仅供本人阅读，可能包含所选引文和真实日期。

## 年度人格

`scripts/personality.py` 从一条合格的短消息中识别两个互不重叠的动作或对象线索。夜谈需要实际邀聊和夜间时刻，探险需要提问与领域信息。排除未指明会话、明显否定、敏感文本、模板旁白、生成指令和转贴。只在至少三条、两个会话、两个日期或夜晚达到相同行为要求后入选。按涉及会话数、日期数、发言数依次降序排名，完全同分按表序揭晓并提示并列。第二名也须独立过门槛。没有达标项时显示暂不判定，隐藏海报保存。

| 人格 | 静态名人彩蛋 | AI 搭档 | 识别举例 |
|---|---|---|---|
| 总导演 | 秦始皇 | 一整个剧组 | 分派任务给不同角色 |
| 创业家 | 马斯克 | 联合创始人 | 产品讨论同时涉及获客、定价等 |
| 科学家 | 牛顿 | 研究助理 | 实验与对照组或假设验证 |
| 艺术家 | 达利 | 创意搭档 | 创作与视觉、风格等要求 |
| 侦探 | 狄仁杰 | 情报分析员 | 核实说法与出处或证据 |
| 辩论家 | 苏格拉底 | 陪练 | 挑战观点、论证或要求反例 |
| 永远的学生 | 孔子 | 私人教师 | 解释原理、举例或逐步学习 |
| 战略家 | 诸葛亮 | 军师 | 对比方案或推演风险 |
| 发明家 | 鲁班 | 工程师 | 动手实现脚本、工具或自动化 |
| 夜谈者 | 李白 | 深夜电台 | 22:00 至次日 06:00 前主动邀聊，凌晨计前一夜 |
| 探险家 | 徐霞客 | 万事通 | 跨至少三个规则领域求知 |
| 完美主义者 | 王家卫 | 首席修改官 | 明确要求另一版或继续精修 |

这些规则从探索与解决、分工与制作、创意与查证、单次提及与多次追问等行为选取证据，不使用名人姓名、心理测评或假想相似度。解释按主行为统计，显示短句长度分布和同一会话反复提及的情况。原始消息不参与海报绘制。`paintPoster` 只接收预设图案序号、人格、静态姓名、搭档和固定 AI 旁白，图案按序号分别绘制。旁白是玩笑。竖版 1080 × 1440 PNG 仅在点击保存时导出，预览来自同一画布。复制指令不携带统计或引文。

## 11 条复核意见逐项处理

测试名可在 `tests/test_pipeline.py`、`tests/test_sources.py` 和 `tests/test_integrity.py` 直接查找。

| 序号 | 最终实现与取舍 | 核对方式 |
|---|---|---|
| 1 | 入口保留技能和独立命令，共用一次本地提取。无追问，旧目标和精力配置保留但不进页面。没有记录时展示覆盖提示。 | `test_legacy_settings_kept_private`、`test_empty_and_protect_old_report`、`test_question_free_surfaces` |
| 2 | 月桶目录按时区、工作范围、排除项和本人归属规则隔离。根路径摘要与数据库许可放在对应组。工具开关在读时裁剪，AG/Orca 共组且以实际启用成员作为组签名。范围改变会保守略过不可拆的旧数据。`--detect` 和实际复用共用兼容性检查。旧摘要只读，旧短语和预览永不回放。导入参与组不新增混合快照。 | `test_switch_other_tool_after_expiry`、`test_legacy_compatibility_and_no_migration`、`test_mirrors_expired_and_disabled`、`test_scope_recheck_and_partial_asof`、`test_bad_v4_and_expired_input` |
| 3 | `--sqlite` 接受已登记本地根，`WRAPPED_SQLITE_DIR` 允许明确的静态文件。仅普通表和已知键，`mode=ro&cache=private`、只读查询、禁信任 schema、内存临时表、锁超时和预算。检查文件标识、元数据及旁文件。并行拷贝 db、wal、shm 无法证明一致，当前对 WAL 及旁文件一律跳过。无写连接，不绕过锁，不删除源旁文件。已验证的是两个合成契约，厂商库仍为 C。 | `test_real_read_only_query` 实测源目录文件集合、字节、mtime、inode 不变。另见 `test_all_static_root_profiles`、`test_wal_lock_and_header`、`test_unsafe_view_and_unknown_key`、`test_uri_specials_and_opt_in_root` |
| 4 | 递归静态字段投影与值校验，只允许固定问题、目录内的人格搭配和通过过滤的原话。转义 HTML 敏感字符与 Unicode 换行，回读断言。脚本、样式严格使用 LF 字节的 SHA-256。无封面和旧计划计分。 | `test_csp_and_injection`、`test_validation_and_viewer`、`test_all_twelve_observed_and_unique`、`browser-smoke.cjs` |
| 5 | `step_index` 不参与事件身份。先按同源会话、事件类型和明确消息 ID 核对，无 ID 时以 UTC 瞬间或日期、正文摘要、出现次数在不同文件间一对一配对。同会话 AG 镜像仅接受与主记录直接重叠的副本。无交集选择可核对的一侧，给 `ambiguous_mirror`，可能少计。 | `test_exact_scenario_and_switches` 的四个文件使用不同位置编号。另见 `test_ag_no_mid_and_invalid_full`、`test_ambiguous_mirror_and_duplicate_positions`、`test_mirror_override_and_duplicate_hardlink`、`test_same_instant_and_automation` |
| 6 | 每次调用重新解析 `WRAPPED_<ID>_ROOT`、工具专属变量及 macOS、Windows、Linux 根，包括 `ORCA_DATA_DIR`、`APPDATA`、`LOCALAPPDATA`、`XDG_CONFIG_HOME`、`XDG_DATA_HOME`。明确根取代默认根，不扩展扫描。 | `test_platform_roots` 和来源用例。实际运行环境为 macOS，Windows、Linux 仅模拟路径规则 |
| 7 | Claude、Gemini 只取不超过 64 KiB 的设置文件中的类型正确的保留字段，并在有贡献时给脚注。当前未排除的工程可在统计 stdout 返回安全末段，月摘要使用摘要别名。过期天数不等同日志实际覆盖。 | `test_retention_bounded_and_readonly`、`test_config_off_and_project_scope`、`test_shrinking_data_and_forbidden_preview` |
| 8 | 本地来源均有独立记忆候选，包括 `~/.orca/bots/*/MEMORY.md`、`SOUL.md` 和分层 memory、rules。明确授权才在 `--detect` 列文件名。有工程排除或仅工作范围时禁用列举。记忆内容不计输入。 | `test_detection_and_memory_separation`、`test_config_off_and_project_scope` |
| 9 | 路径检测关注绝对、盘符和家目录，保留 CI/CD。身份证含生日及校验位校验。对 TSV 做公式前缀防护、换行、反斜杠和制表符成对转义。附属 `.scope.json` 保存范围及内容摘要，旧 TSV 在受限制范围内不可回放。该摘要用于防误用，不提供防恶意篡改的认证。 | `test_identity_checks`、`test_chinese_and_tsv`、`test_prior_tsv_filter_and_integrity`、`test_sensitive_egress` |
| 10 | 文本时分补秒，`[id=…]` 可选。明确整组日期且所有带时标消息含助手都不矛盾时才能给缺时标的输入按日归期。日期精度不进小时统计。无会话号时只折叠完整相同的有序记录，部分重合保留并标可能重复。 | `test_text_header_scope_and_roles`、`test_assistant_date_conflict_and_import_exclusion`、`test_transcript_without_session_id`、`test_provider_by_format_matrix` |
| 11 | 裸 `kimi`、`claude` 与未识别的工具参数在发现前返回 2。别名目录 `imports/kimi` 固定为 Web。首个瞬间的空区间允许 `end=None`。月份标签接受中文、英文、ISO，拒绝错年、月份越界或混合标签。 | `test_bad_args`、`test_exact_empty_boundary`、`test_label_whitelist`、`test_auto_and_aliases` |

## 实测与复现

```sh
python3 -EBS -m unittest discover -s tests -v
python3 -EBS tests/make_example.py
node tests/browser-smoke.cjs
```

在 Python 3.9.6 上通过 75 项，失败 0 项。测试隔离 HOME、XDG、临时目录和工具根。CLI 回归使用空标准输入并用审计钩子拦截套接字、额外进程与越界读写。用户入口只需 Python 标准库。浏览器测试为开发工具，使用已有 Node.js 与 Chrome，可以指定 `CHROME_BIN`。

- `test_story.py` 检查年界、临界时分秒、同分、时区、日期精度、当前年度截断、聚合与逐字引文的区别、最长会话、奇思妙想、跨日对照、旧摘要不补写故事、隔离下载根与排除项。十二种人格逐个触发，另验单词、姓名、单场、同日或仅有夜间时刻等不能独立定型。
- 合成示例固定为上海时间 2026-12-20 12:00 截止。首跑与重跑均为 1,284 条本人输入、234 段会话、215 个活跃日。Claude Code 484、Codex 372、Orca 260、Doubao 168。关闭 Orca 后 Antigravity 承接 260，总量不变。两侧关闭剩 1,024 条。
- 最常聊的问题涉及网页适配手机，在 18 段会话出现 26 次。最晚为 10 月 17 日 02:13:09，归属 16 日夜间。「再给我一版。」逐字出现 41 次。最长一场 32 条本人发言。奇思妙想为章鱼与键盘。时间线为 1 月 2 日和 11 月 24 日。年度人格为完美主义者，彩蛋王家卫，搭档首席修改官。
- `browser-smoke.cjs` 通过临时 Chrome 配置与离线调试管道实测 1280 × 800、390 × 844、320 × 568 三个视口。每个恰好八页。覆盖按钮、键盘、滚轮、触摸、重看、低动态偏好、空数据、长句、年界、仅有汇总、注入防护与 CSP。统计外部请求与运行和控制台错误均为 0。核验 PNG 尺寸与预览字节相同，画布不含私人引文，十二套图案、配色与文字均已渲染。剪贴板使用隔离替身验证写入内容与拒绝后的手动复制路径，未更改真实剪贴板。

保留小型回归场景 `tests/helpers.py`，另含缺少时间的导入和未知数据库。2026 年 12 月、上海时区的精确结果如下。

| 操作 | 输入 | 会话 | 来源拆分 | 峰值 |
|---|---:|---:|---|---|
| 首跑 | 6 | 4 | Claude Code 1、Codex 1、Orca 3、豆包 1 | 09 时，09 和 10 时各 3 |
| 同输入重跑 | 6 | 4 | 与首跑一致，导入四份计一次 | 09 时 |
| 关闭 Orca | 5 | 4 | Claude Code 1、Codex 1、Antigravity 2、豆包 1 | 09 时 |
| 恢复 Orca，移出豆包 | 5 | 3 | Claude Code 1、Codex 1、Orca 3 | 10 时 |


## 适用边界

- 仓库下载需要已有访问权限，未验证匿名可读性。无浏览器或文件打开能力时以本机路径交付。移动端为 Chrome 模拟视口，未在真实 iOS、Android 或所有系统字体环境验证。
- 原四类读取器沿用既有项目契约。新增客户端、托管镜像、AG full、ChatGPT Web、Claude Web、DeepSeek 的候选结构只用合成样本验证。其余 Web/App 可用四种本地统一导入。SQLite 厂商表结构待证，热库、WAL、锁、损坏、未知表和不匹配字段均跳过。不会尝试恢复缓存、解密、读取账号或更改应用设置。
- 日志保留期、单行和总预算、启用范围、缺失会话号、复制品错位及无法核实的短句都可能影响覆盖。规则偏中文短文本，不能理解全部语义或识别所有隐私。只在本机查看 HTML、可选 JSON、历史和 TSV。无会话号且部分重合的导入仍可能多计。没有可用时间时不从文件时间猜测。年内样本的稀疏程度会影响人格揭晓，并非人人都能触发。
- 不主动调用 Git 采集、外部解压程序、用户登录态、云端服务或系统安装。其他平台、解压成功路径和未提供的真实格式仍需另行验证。
