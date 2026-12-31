# Zero-Interaction Multi-Agent Wrapped 技术架构与实现设计规范

> **文档状态**：Implementation-Ready（可直接交由 Codex 执行实现与自动化测试）\
> **目标目录**：`.`（禁止修改上游全局目录 `~/.agents/skills/wrapped/`，禁止执行 `git init`）\
> **运行约束**：Python 3.9+ 纯标准库（零第三方依赖）、日志/数据库严格只读、零外网请求、全流程零交互

---

## 目录

1. [目标与架构总览](#1-目标与架构总览)
2. [零交互端到端工作流设计](#2-零交互端到端工作流设计)
3. [可插拔多 Agent 适配器架构](#3-可插拔多-agent-适配器架构)
4. [全量工具适配器详细规范（Core + Tier 1 + Tier 2 + Tier 3）](#4-全量工具适配器详细规范core--tier-1--tier-2--tier-3)
5. [跨切面工程规范（CLI、输出 Schema、快照、去重、中文本地化）](#5-跨切面工程规范cli输出-schema快照去重中文本地化)
6. [隐私、安全与 `build.py` / `template.html` 精确改造](#6-隐私安全与-buildpy--templatehtml-精确改造)
7. [打包、安装与上游共存方案](#7-打包安装与上游共存方案)
8. [Codex 分阶段实施清单（File-by-File）](#8-codex-分阶段实施清单file-by-file)
9. [自动化测试方案（`unittest` + 合成 Fixtures）](#9-自动化测试方案unittest--合成-fixtures)
10. [Codex 实现必查边界条件（Edge Cases Checklist）](#10-codex-实现必查边界条件edge-cases-checklist)

---

## 1. 目标与架构总览

### 1.1 核心改造目标

将基线 `/wrapped` Skill 升级为 **零交互（Zero-Interaction）**、**全生态多 Agent（含主流国产 AI IDE / CLI / 框架与云端导出客户端）** 的个人回顾与规划引擎：

1. **彻底消除提问与中断**：首次运行与后续运行均不再停下问 3 个欢迎问题、不再追问 2 个目标问题、不再在结尾询问是否修改 `cleanupPeriodDays` 或配置月度定时任务；单次触发一气呵成输出并打开 HTML 报告。
2. **全量工具覆盖（4 Core + 5 Tier 1 + 5 Tier 2 + 1 统一 Tier 3 导入器）**：
   - **Core（保留并增强）**：Claude Code、Codex、Antigravity（App/IDE/CLI）、Gemini CLI
   - **Tier 1（本地明文 JSONL/JSON 原生适配器）**：WorkBuddy（腾讯）、Qwen Code（通义千问 CLI）、Kimi CLI（Kimi Code）、Qoder（阿里 Qoder / QoderWork）、Orca（托管 `agy-sessions` + Bot 记忆）
   - **Tier 2（本地只读 SQLite 原生适配器）**：Trae（字节 Trae IDE / Trae CN）、CodeBuddy（腾讯）、Lingma（阿里通义灵码）、OpenClaw、CoPaw
   - **Tier 3（本地导入统一适配器）**：`~/.config/wrapped/imports/`，按目录/结构/文件名识别并还原真实工具名（豆包 `Doubao`、腾讯元宝 `Yuanbao`、DeepSeek `DeepSeek`、Kimi Web/App `Kimi Web`、智谱清言 `Zhipu Qingyan`、文心一言 `Ernie`、ChatGPT Web `ChatGPT Web`、Claude Web `Claude Web` 及通用导出）
3. **中英双语与本土工程健壮性**：修复基线在中文月份标签（`2026年12月`）、中文词频统计（`--count` 的 `\w` 词边界缺陷）、中文高频短语提取、中文隐私手机号/身份证/国产云密钥拦截、以及中文分享图 Canvas 换行上的全部短板。

### 1.2 架构选型：模块化 `scripts/adapters/` vs 单文件

**明确决策：采用模块化 `scripts/adapters/` 包 + 薄编排入口 `scripts/sessions.py`**，同时 100% 保留 `python3 scripts/sessions.py ...` 现有 CLI 调用方式。

**选型理由：**
1. **零部署摩擦**：Python 执行 `python3 scripts/sessions.py` 时会自动将脚本所在目录 `skills/wrapped/scripts/` 加入 `sys.path[0]`，因此 `from adapters import ...` 在任意工作目录下均可直接导入，无需 `pip install` 或设置 `PYTHONPATH`。
2. **可维护性与故障隔离**：15 个适配器 + 只读 SQLite 工具 + 多格式导入器若堆入单文件将超过 3,500 行；拆分后每个适配器控制在 80–220 行，边界清晰，方便 Codex 逐个实现与独立单元测试。
3. **跨平台 `ProcessPoolExecutor` 安全**：macOS 与 Windows 默认使用 `spawn` 启动子进程；将并发工作函数保持为顶层可 pickle 函数 `record_adapter_file(adapter_id, filepath, start, end, tz)`，子进程通过注册表按 `adapter_id` 解析单文件并返回事件流，主进程按确定顺序回放至 `Reader`。
4. **动态路径解析（可测试性刚性约定）**：禁止在模块 import 阶段把 `HOME`、`CLAUDE_DIR`、`STATE` 等环境变量写死为不可变常量；所有路径解析必须通过函数实时读取 `os.environ`（如 `get_home()`、`get_state_dir()`、`adapter.resolve_roots()`），确保单元测试可在单进程内通过 `monkeypatch`/`unittest.mock.patch.dict(os.environ, ...)` 100% 隔离真实用户目录。

### 1.3 目录结构设计

```text
./
├── README.md                              # 项目说明、安装方式、支持工具清单、Tier-3 导入目录指南、测试命令
├── docs/
│   └── TECHNICAL_DESIGN.md                # 本文档
├── tests/                                 # 纯 stdlib unittest 自动化测试套件（全部使用合成 fixtures）
│   ├── __init__.py
│   ├── helpers.py                         # 临时 HOME/环境变量隔离夹具、SQLite/JSONL 构造器
│   ├── test_core_adapters.py              # Claude Code / Codex / Antigravity / Gemini CLI
│   ├── test_tier1_adapters.py             # WorkBuddy / Qwen Code / Kimi CLI / Qoder / Orca (+ Antigravity 去重)
│   ├── test_tier2_sqlite_adapters.py      # _sqlite_utils (RO/WAL/损坏) / Trae / CodeBuddy / Lingma / OpenClaw / CoPaw
│   ├── test_tier3_imports.py              # 8+ 云端客户端多格式解析、provider 识别、mtime 回退、空目录容错
│   ├── test_sessions_pipeline.py          # --detect、config.md、v1/v2/v3 快照合并、中英文 --count/phrases、--git
│   └── test_build_and_zero_interaction.py # build.py 中英文校验、PII/密钥拦截、模板与 Skill 零交互合规检查
└── skills/
    └── wrapped/
        ├── SKILL.md                       # 零交互主流程指令
        ├── reference.md                   # 命令、全工具路径表、config.md 规范、Tier-3 导入指南
        ├── eval.md                        # 自检清单（含零交互合规项）
        ├── agents/
        │   └── openai.yaml                # 零交互触发元数据
        ├── assets/
        │   ├── template.html              # 保留原版视觉与 WebGL 引擎，仅做极小范围零交互/中文兼容升级
        │   └── thumb.png                  # 原样保留
        └── scripts/
            ├── sessions.py                # CLI 入口、Reader/Recorder、快照合并、统计/主题/词频/Git 汇总
            ├── build.py                   # JSON 校验、PII/密钥拦截、历史保存、HTML 构建
            └── adapters/
                ├── __init__.py            # 注册表、规范名与别名解析、统一遍历接口
                ├── base.py                # BaseAdapter 抽象基类、通用路径/时间/文本/过滤辅助
                ├── _agy_common.py         # Antigravity & Orca 共享的 transcript(_full).jsonl 解析器
                ├── _sqlite_utils.py       # Tier 2 共享只读 SQLite 安全读取与 KV/JSON 递归提取器
                ├── claude_code.py         # Core 1: Claude Code
                ├── codex.py               # Core 2: Codex
                ├── antigravity.py         # Core 3: Antigravity
                ├── gemini_cli.py          # Core 4: Gemini CLI
                ├── workbuddy.py           # Tier 1: WorkBuddy
                ├── qwen_code.py           # Tier 1: Qwen Code
                ├── kimi_code.py           # Tier 1: Kimi CLI
                ├── qoder.py               # Tier 1: Qoder
                ├── orca.py                # Tier 1: Orca (agy-sessions + ~/.orca/bots 记忆)
                ├── trae.py                # Tier 2: Trae / Trae CN
                ├── codebuddy.py           # Tier 2: CodeBuddy
                ├── lingma.py              # Tier 2: Lingma
                ├── claw.py                # Tier 2: OpenClaw & CoPaw（两个独立 Adapter 类）
                └── imports.py             # Tier 3: 统一本地导出导入器
```

---

## 2. 零交互端到端工作流设计

### 2.1 状态机对比

```text
[原版流程]
触发 -> 选周期 -> Step 2 欢迎并问3个问题 -> ⏸ 等待用户回复 -> 写 config.md
     -> 收集证据 -> 生成 HTML -> Step 5 追问 cleanupPeriodDays / 月度定时 -> ⏸ 等待回复

[新版零交互流程]
触发 -> Step 1 选周期
     -> Step 2 自动 --detect + 静默引导（无 config.md 时自动推断并写入，有则直接复用）
     -> Step 3 只读收集全部已启用 AI 工具 / 记忆 / Git / 连接器证据 + 自动推断目标与能量项
     -> Step 4 校验 JSON、写历史、构建并打开 HTML 页面
     -> Step 5 输出极简 2 行交付消息（附被动提示，无任何追问） + 清理 scratch 目录
```

### 2.2 Step 1：周期自动决策（保留且支持中英文触发词）

- 若用户已显式指定周期（如 `2026`、`2026-11`、`november`、`11月`、`本月`、`今年`、`去年`），直接使用。
- 否则不提问，沿用默认规则：
  - **12 月**：今年至今（YTD），规划明年。
  - **1 月**：去年全年，规划今年。
  - **其他月份前 7 天**：刚结束的上个月，规划本月。
  - **其余日期**：本月至今（MTD），规划下个月。

### 2.3 Step 2：自动首次引导（Auto-Bootstrap，彻底移除 Welcome Q&A）

当 `~/.config/wrapped/config.md` **不存在**时，Agent 按以下确定性规则自动初始化并直接继续，**严禁暂停等待用户回复**：

1. 执行 `python3 scripts/sessions.py --detect`，读取返回的 `bootstrap_defaults`、各工具检测结果与 `memory_sources`。
2. 自动确定默认配置：
   - **Name（称呼）**：优先级 `本地记忆文件明确称呼` > `bootstrap_defaults.name`（`git config --global user.name` 的首名或完整中文名） > `OS 当前用户名` > `"You"`。
   - **Time zone（时区）**：优先级 `记忆文件/日历常驻时区` > `bootstrap_defaults.timezone`（本机时区） > 本机系统时钟。
   - **Scope（范围）**：默认 `work and personal`（仅当用户在触发句中明确要求“只看工作 / work only”时设为 `work only`）。
   - **Skip folders（跳过目录）**：默认 `none`。
   - **People（人物显示）**：默认 `first names`。
   - **Sources（数据源）**：
     - 勾选 `[x]` 所有已检测到日志/记忆的 AI 工具、所有已检测到的 Tier-3 导入 Provider、Git commits，以及已连接的非敏感工作应用（日历、会议纪要、邮件、文档、IM 等）。
     - 不勾选 `[ ]` 银行/金融/健康类应用，以及未连接的工具。
3. 自动将配置写入 `~/.config/wrapped/config.md`（目录 `0o700`，文件 `0o600`），格式遵循 `reference.md`。
4. **后续运行**：直接读取 `~/.config/wrapped/config.md` 并执行 `--detect`。
   - 若检测到新安装的 AI 工具或新放入 `imports/` 的 Provider，在本次运行中自动纳入统计并可同步补充到 `config.md`（不覆盖用户手工取消勾选 `[ ]` 的工具）。
   - **严禁**因为 `saved_plans` 为空而回头向用户提问目标或能量问题。
   - **例外**：仅当用户显式说出 `/wrapped settings` 或明确要求修改设置时，才展示当前配置并按用户指令更新。

### 2.4 目标与能量项的纯证据自动推断规范

由于不再通过问答获取用户回答，Agent 必须按以下优先级从本地证据推断规划卡片字段：

1. **`plan.goal`（下一周期目标）**：
   - **优先级 1（既有明确计划）**：若 `saved_plans` 中存在覆盖下一周期（或当年）的目标，或本地记忆文件（`MEMORY.md`、`SOUL.md`、`CLAUDE.md`、`AGENTS.md`、工作目标文档）中存在明确写出的目标句，提炼为 `plan.goal.text`，若为原文明确目标可设 `source: "you"`，若为综合归纳则设 `source: "guess"`。
   - **优先级 2（纯行为推断）**：综合高频主题（`themes`）、近 30 天持续投入的核心项目（`projects` / `git.top_repos`）、未完成但高投入事项（`unfinished`）推断一个具体、可衡量的下一周期目标，并设置 `source: "guess"`（页面自动显示 `"My guess. Change it."` 印章提示可随时调整）。
2. **`plan.loves`（热爱的方向）**：
   - 若记忆文件或聊天中有明确自述偏好，或行为证据非常显著（例如连续多周深夜自发推进的个人项目、高频高频复用工作流），提炼为一句简洁客观的短语；若证据不足则直接留空（`null`），绝不编造“你说过你喜欢……”。
3. **`energy.gave`（赋予能量的事，最多 4 条）**：
   - 从真实证据提炼：长周期深度投入且持续推进的项目、最高频正反馈/收尾的交付事件、反复自建自动化/Skill 的方向、高频协作并产出的里程碑。每条附具体数字或事实支撑。
4. **`energy.drained`（消耗能量的事，最多 4 条）**：
   - 从真实证据提炼：反复报错返工/打断的提示词模式（通过 `--count` 验证）、中途停滞的高投入项目（`unfinished`）、密集碎片化会议日（如有日历连接器）、或高频重复手工任务（对应 `automate`）。每条必须客观、有证据支撑。

### 2.5 Step 5：移除结尾追问，改为被动脚注提示

- **彻底移除原 Step 5 第 3 项**：
  - 不再询问用户是否修改 `~/.claude/settings.json` 中的 `cleanupPeriodDays`。
  - 不再询问用户是否设置每月 1 号的定时 `/wrapped` 任务。
- **被动保留机制提示**：
  - 当 `claude_code.keeps_a_year == false`、`gemini_cli.sessionRetention` 偏短、`logs_start` 晚于周期起始超过 7 天、或 Tier-3 导入文件缺少消息级时间戳时，将具体事实写入 `numbers.footnote`（以及交付回复中的一句纯陈述性备注，不带问号、不要求用户确认）。
- **最终交付消息严格约束（2 行 + 可选 1 行被动备注）**：
  1. 页面已打开（或已生成）及本地路径链接，说明最后 4 张卡片是下一周期计划。
  2. 告知用户可直接要求修改任意内容，且可使用 **Share this card** 导出单卡图片。
  3. 仅当存在日志保留期不足、导入缺少精确时间戳、或发现疑似 Prompt Injection 内容时，附加一句简短陈述备注（禁止发问）。

### 2.6 Skill 文档逐文件精确修改点

| 文件 | 必须修改内容 |
|---|---|
| `SKILL.md` | 1) 更新顶部 `description` 包含国产/多 Agent 工具及零交互特性；2) 将“welcome, one reply, then page”改为单次零交互全自动执行；3) 重写 Step 2 为“Auto-Bootstrap & Settings（Zero-Interaction）”，删除 3 问欢迎词与后续 2 问回退；4) Step 3 补充全部新工具记忆路径与目标/能量自动推断准则；5) Step 4 删除“Start the plan from their answers”，改为基于证据与既有计划生成；6) Step 5 删除 `cleanupPeriodDays` 与月度 cron 追问，改为被动说明。 |
| `reference.md` | 1) 更新命令示例（新增新工具 `--skip-tools` 示例）；2) 扩展“Detected local AI tools and memory paths”为完整 4 组（Core / Tier 1 / Tier 2 / Tier 3 Imports）路径与环境变量表；3) 新增 `~/.config/wrapped/imports/` 目录结构与导出格式说明；4) 更新 `config.md` 模板示例；5) 更新 `sessions.py` 字段映射表（含 `bootstrap_defaults`、`detected_tools`）。 |
| `eval.md` | 1) 新增 **Zero-Interaction** 检查段（验证未出现欢迎提问、未因缺计划暂停、未出现结尾追问）；2) 修改 Plan quality #1 支持纯证据推断 `source: "guess"`；3) 修改 Privacy #2 去除“unless the user raised them in their answers”；4) 修改 Build #4 为“无任何追问的极简交付消息”。 |
| `agents/openai.yaml` | 修改 `short_description` 和 `default_prompt`，删除 `"Welcome me, ask about my goal and what gives me energy"`，改为零交互一次性执行提示。 |

---

## 3. 可插拔多 Agent 适配器架构

### 3.1 核心契约（`scripts/adapters/base.py`）

```python
from __future__ import annotations
import dataclasses
import datetime as dt
from typing import Any, Callable, Iterable, Optional

@dataclasses.dataclass
class DetectedTool:
    adapter_id: str
    display_name: str
    installed: bool = True
    sessions: int = 0
    oldest: Optional[str] = None          # YYYY-MM-DD
    newest: Optional[str] = None          # YYYY-MM-DD
    memory_files_count: int = 0
    memory_files: list[str] = dataclasses.field(default_factory=list)
    instruction_files: list[str] = dataclasses.field(default_factory=list)
    extra: dict[str, Any] = dataclasses.field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            'installed': self.installed,
            'sessions': self.sessions,
            'memory_files_count': self.memory_files_count,
            'memory_files': self.memory_files,
        }
        if self.instruction_files:
            # 保持向后兼容：单文件时保留 instruction_file，多文件同时提供 instruction_files
            d['instruction_file'] = self.instruction_files[0]
            if len(self.instruction_files) > 1:
                d['instruction_files'] = self.instruction_files
        if self.oldest:
            d['oldest'] = self.oldest
        if self.newest:
            d['newest'] = self.newest
        d.update(self.extra)
        return d


class BaseAdapter:
    """所有工具适配器的统一抽象基类。"""
    id: str = ''                          # 稳定机读标识，如 "claude_code", "workbuddy", "trae"
    display_name: str = ''                # 展示与快照主键，如 "Claude Code", "WorkBuddy", "Trae"
    aliases: tuple[str, ...] = ()         # 用于 --skip-tools / config.md 归一化匹配的别名
    tier: int = 0                         # 0=Core, 1=Plaintext JSONL, 2=SQLite, 3=Imports
    supports_multiprocess: bool = False   # True 时由 Reader.read_all() 并行调用 parse_file

    def detect(self) -> Optional[dict[str, Any]]:
        """只读检测本机是否安装/存在日志或记忆。未检测到返回 None。"""
        raise NotImplementedError

    def collect(self, reader: Any) -> dict[str, Any]:
        """收集周期内全部事件写入 reader，返回统计字典 {'files': N, 'read': M, ...}。"""
        raise NotImplementedError

    def parse_file(self, recorder: Any, filepath: str) -> bool:
        """当 supports_multiprocess=True 时，解析单个日志文件向 recorder 发射事件。"""
        return False

    def discover_memories(self) -> tuple[list[str], int, list[str]]:
        """返回 (memory_files[:15], memory_total, instruction_files)，均已 short_path 处理。"""
        return [], 0, []

    def discover_cwds(self, start: dt.datetime, skip_set: set[str]) -> set[str]:
        """返回周期内触及的真实工作目录集合，供 --git 统计提交使用。"""
        return set()
```

### 3.2 注册表与别名解析（`scripts/adapters/__init__.py`）

注册表按确定顺序管理全部 15 个适配器实例：

```python
ADAPTER_CLASSES = [
    # Core (Tier 0)
    ClaudeCodeAdapter,      # id="claude_code",  display_name="Claude Code"
    CodexAdapter,           # id="codex",        display_name="Codex"
    AntigravityAdapter,     # id="antigravity",  display_name="Antigravity"
    GeminiCliAdapter,       # id="gemini_cli",   display_name="Gemini CLI"
    # Tier 1: Plaintext JSONL / JSON
    WorkBuddyAdapter,       # id="workbuddy",    display_name="WorkBuddy"
    QwenCodeAdapter,        # id="qwen_code",    display_name="Qwen Code"
    KimiCodeAdapter,        # id="kimi_code",    display_name="Kimi CLI"
    QoderAdapter,           # id="qoder",        display_name="Qoder"
    OrcaAdapter,            # id="orca",         display_name="Orca"
    # Tier 2: Read-Only SQLite
    TraeAdapter,            # id="trae",         display_name="Trae"
    CodeBuddyAdapter,       # id="codebuddy",    display_name="CodeBuddy"
    LingmaAdapter,          # id="lingma",       display_name="Lingma"
    OpenClawAdapter,        # id="openclaw",     display_name="OpenClaw"
    CoPawAdapter,           # id="copaw",        display_name="CoPaw"
    # Tier 3: Unified Local Imports
    ImportsAdapter,         # id="imports",      display_name="Local Imports"
]
```

> **执行顺序与去重约定**：`OrcaAdapter` 在 `AntigravityAdapter` 之后（或之前）执行时共享 `Reader.cross_tool_conv_ids`；规定 **Orca 优先注册或按 `realpath` + `conv_id` 去重**——由于 Orca 路径位于 `.../orca/agy-sessions/...` 特征更强，建议在 `sessions.py` 调度时将 `orca` 与 `antigravity` 之间的去重基于全局 `(conv_id, iso_ts, text)` 与 `realpath` 完成，详见第 4.2.5 节与第 5.3 节。

**别名归一化函数 `normalize_token(s)`：**
- 执行 `re.sub(r'[\s_\-./]+', '', s.strip().casefold())`。
- 映射表同时索引：
  1. 每个适配器的 `id`、`display_name` 和全部 `aliases`；
  2. Tier 3 全部内置云端客户端的规范名及中英文别名（如 `doubao`/`豆包` -> `Doubao`，`yuanbao`/`元宝`/`腾讯元宝` -> `Yuanbao`，`deepseek` -> `DeepSeek`，`kimiweb`/`kimi-web` -> `Kimi Web`，`zhipu`/`chatglm`/`智谱清言` -> `Zhipu Qingyan`，`ernie`/`文心一言` -> `Ernie`，`chatgpt`/`chatgptweb` -> `ChatGPT Web`，`claudeweb` -> `Claude Web`）。
- 冲突规避：
  - `claude` 映射到 `Claude Code`，`claude-web` / `claudeweb` / `claude.ai` 映射到 `Claude Web`；
  - `kimi` / `kimi-code` / `kimi-cli` 映射到 `Kimi CLI`，`kimi-web` / `kimi-app` 映射到 `Kimi Web`；
  - `codex` 映射到 `Codex`，`chatgpt` / `chatgpt-web` 映射到 `ChatGPT Web`。

### 3.3 `Reader` 扩展接口（保持完全向后兼容）

在原有 `Reader` 基础上增加以下轻量能力：

1. **`prompt(..., time_precise: bool = True, adapter_id: Optional[str] = None)`**：
   - 当 `time_precise=False`（如 Tier 3 导入文件仅依赖文件 `mtime` 回退）时：
     - 正常累加 `prompts`、`sessions`、`days`、`weekdays`、`agents`、`projects`、`session_prompts`、`session_info`、`agent_first`、`typed`、`counters`、`phrases`；
     - **不累加 `b['hours'][t.hour]`**，防止批量导出文件的 `mtime` 小时伪造出一个假的高峰时段！
2. **`Reader.off`**：保存已关闭的工具规范名集合，供 `ImportsAdapter` 过滤单个被禁用的云端 Provider（如 `--skip-tools doubao`）。
3. **`Reader.seen_realpaths: set[str]` 与 `Reader.seen_conv_ids: dict[str, str]`**：
   - 防止软链接/重复挂载导致同文件读取两次；
   - 供 `Antigravity` 与 `Orca` 进行跨工具 `conv_id` 去重。
4. **`Reader.read_all_adapter(adapter, files)`**：
   - 复用现有 `SMALL = 100_000_000` 阈值与 `WORKERS = 4` 并发逻辑；
   - 调用顶层函数 `record_adapter_file(adapter.id, f, self.start, self.end, TZ)`，确保 `spawn` 模式下子进程安全。

---

## 4. 全量工具适配器详细规范（Core + Tier 1 + Tier 2 + Tier 3）

### 4.1 Core（原版 4 工具，保留并增强）

| # | `id` / `display_name` | 环境变量 & 默认根目录 | 日志与回退路径 | 记忆与指令文件 | 增强要点 |
|---|---|---|---|---|---|
| 1 | `claude_code` / `Claude Code` | `CLAUDE_CONFIG_DIR`（默认 `~/.claude`） | `projects/*/*.jsonl`；`history.jsonl` 回退 | `projects/*/memory/*.md`、`CLAUDE.md` | 保持 sidechain/meta/compact/non-human/tool_result 过滤、Skill 与 model 统计、`cleanupPeriodDays` 检测（仅作被动信息）。 |
| 2 | `codex` / `Codex` | `CODEX_HOME`（默认 `~/.codex`） | `sessions/**/*.jsonl`、`archived_sessions/*.jsonl*`（支持 `.zst`）；`history.jsonl` 回退 | `memories/**/*.md`、`memories_v2/*.md`、`AGENTS.md` | 保持 `parent_thread_id`/`source=='exec'`/subagent 过滤、3 秒 fork 窗口去重、`CODEX_PREAMBLE` 剥离。 |
| 3 | `antigravity` / `Antigravity` | `ANTIGRAVITY_HOME`（默认 `~/.gemini/antigravity{,-ide,-cli}`） | `brain/*/.system_generated/logs/{transcript_full.jsonl,transcript.jsonl}` | `knowledge/**/*.md`、`~/.gemini/GEMINI.md` | **增强**：同一 `brain/<conv_id>` 下优先读取非空 `transcript_full.jsonl`，不存在时回退 `transcript.jsonl`，绝不重复读取两者；支持与 Orca 的 `conv_id` 去重。 |
| 4 | `gemini_cli` / `Gemini CLI` | `GEMINI_HOME`（默认 `~/.gemini`） | `tmp/*/chats/*.{json,jsonl}`；`tmp/*/logs.json` 回退 | `~/.gemini/GEMINI.md` | 保持 `.project_root` 映射、`$set` 增量合并、`sessionRetention.maxAge` 检测。 |

---

### 4.2 Tier 1：本地明文 JSONL / JSON 原生适配器（5 工具）

#### 4.2.1 WorkBuddy（腾讯 WorkBuddy）— `scripts/adapters/workbuddy.py`
- **标识**：`id = "workbuddy"`，`display_name = "WorkBuddy"`，`aliases = ("wb", "tencent-workbuddy", "腾讯workbuddy")`
- **路径与环境变量**：
  - `WORKBUDDY_HOME`（优先）；未设置时依次检查 `~/.workbuddy`，macOS 额外兼容 `~/Library/Application Support/WorkBuddy`（仅当存在时纳入）。
- **日志源**：
  - 主日志：`projects/**/*.jsonl` 及 `sessions/**/*.jsonl`（按 `realpath` 去重）。
  - 可选元数据：`sessions.json`（用于补充 `session_id -> cwd / title / created_at` 映射）。
  - 可选只读 SQLite 回退：`workbuddy.db`（通过 `_sqlite_utils.py` 只读查询，仅在存在表且包含未被 JSONL 覆盖的 session 时补充计数）。
- **JSONL 解析规则**：
  - 兼容 Claude Code 风格（`type == "user"|"assistant"`, `message.content`, `sessionId`, `timestamp`, `cwd`, `isSidechain`, `isMeta`）及通用对话风格（`role == "user"|"assistant"`, `content`/`text`, `session_id`, `created_at`/`ts`, `workspace`/`projectPath`, `model`）。
  - 过滤 `tool_result` 块、`isSidechain`/`isMeta`、以及 `BUILTIN_CMDS` 内置斜杠命令。
  - 从 `tool_use`（`Skill`）或用户 `/skill-name` 提取技能计数；从 assistant 消息提取 `model`。
- **记忆与规则**：`projects/*/memory/*.md`、`memory/**/*.md`、`rules/**/*.md`、`WORKBUDDY.md`、`CLAUDE.md`（限 `$WORKBUDDY_HOME` 内）。
- **`discover_cwds`**：扫描近期 JSONL 首部 `cwd`/`workspace` 与 `sessions.json` 中的项目路径。

#### 4.2.2 Qwen Code（通义千问 CLI / 扩展）— `scripts/adapters/qwen_code.py`
- **标识**：`id = "qwen_code"`，`display_name = "Qwen Code"`，`aliases = ("qwen", "qwencode", "qwen-cli", "通义千问")`
- **路径与环境变量**：
  - 优先 `QWEN_HOME`，其次 `QWEN_DATA_DIR`，默认 `~/.qwen`。
- **日志源（双格式兼容）**：
  1. **新版项目 JSONL**：`projects/*/chats/*.jsonl`、`projects/*/chats/archive/*.jsonl`、`archive/**/*.jsonl`。
  2. **旧版 Gemini-CLI 派生格式**：`tmp/*/chats/*.json`、`tmp/*/chats/*.jsonl`、`tmp/*/logs.json`（配合同目录 `.project_root` 推断项目路径）。
- **解析规则**：
  - 新版 JSONL：读取每行 JSON，识别 `type`/`role == "user"`（排除 `tool_result`/system/meta），提取 `content`/`message.content`/`text`、`timestamp`/`createdAt`/`ts`、`sessionId`/`session_id`（缺省用文件名 stem）、`cwd`（缺省从 `projects/<encoded_dir>` 或 `.project_root` 反解，无法解析时落入 `"qwen-code"`）。
  - 旧版格式：复用与 `GeminiCliAdapter` 相同的 `$set` / `messages[]` / `logs.json` 回退逻辑，并用 `have` 集合确保已有完整 chat 的 `sessionId` 不被 `logs.json` 重复计数。
  - 从 assistant 消息记录 `model`；从 `/skill` 或 `tool_use` 记录 `skills`。
- **记忆与规则**：`$QWEN_HOME/QWEN.md`、`$QWEN_HOME/memory/**/*.md`、`$QWEN_HOME/projects/*/memory/*.md`。

#### 4.2.3 Kimi CLI（Kimi Code）— `scripts/adapters/kimi_code.py`
- **标识**：`id = "kimi_code"`，`display_name = "Kimi CLI"`，`aliases = ("kimi", "kimicode", "kimi-cli", "kimi-code", "moonshot")`
- **路径与环境变量**：
  - `KIMI_CODE_HOME`（优先）；未设置时检查 `~/.kimi-code` 与 `~/.kimi`（两者均存在时合并扫描并按 `realpath` 去重）。
- **日志与元数据布局**：
  - 会话目录：`sessions/*/*/`（两级 `<work_dir_hash>/<session_id>/`）以及兼容一级 `sessions/*/`。
  - 单会话内文件：
    - `wire.jsonl`（Kimi Wire Protocol 事件流，含精确时间戳与 `TurnBegin` / `UserInput` / `StepBegin` / `ModelInfo`）
    - `context.jsonl`（OpenAI 风格消息上下文，每行 `{"role": "user"|"assistant", "content": ...}`）
    - 可选元数据：`meta.json`、`state.json`、`session_index.jsonl`（位于根目录或会话目录，提供 `work_dir` / `cwd`、`session_id`、`created_at`）。
- **防重复解析优先级（关键设计）**：
  - 按会话目录聚合：
    1. 若该会话目录存在 `wire.jsonl`，优先解析 `wire.jsonl`：
       - 识别 `message.type in ("TurnBegin", "UserMessage", "user_input")` 或顶层 `type == "TurnBegin"`，提取 `payload.user_input` / `payload.content` / `content`（支持纯字符串或 ContentPart 列表）与 `timestamp`；
       - 同步提取 `model`（`ModelInfo`/`StepBegin`/`assistant` 事件）与斜杠技能。
    2. 仅当 `wire.jsonl` 不存在或未解析出任何用户消息时，回退解析同目录 `context.jsonl`：
       - 提取 `role == "user"`（忽略 `role == "system"` / `tool`），时间优先级为消息内 `timestamp`/`created_at` > `meta.json` 时间 > 文件 `mtime`（使用 `mtime` 回退时传 `time_precise=False` 并附诊断 note）。
  - 绝不将同一会话的 `wire.jsonl` 与 `context.jsonl` 双重计入。
- **记忆与规则**：`$KIMI_CODE_HOME/KIMI.md`、`$KIMI_CODE_HOME/AGENTS.md`、`$KIMI_CODE_HOME/memory/**/*.md`。

#### 4.2.4 Qoder（阿里 Qoder CLI / QoderWork）— `scripts/adapters/qoder.py`
- **标识**：`id = "qoder"`，`display_name = "Qoder"`，`aliases = ("qoderwork", "qoder-cli", "阿里qoder")`
- **路径与环境变量**：
  - `QODER_CONFIG_DIR`（优先），其次 `QODER_HOME`，默认检查 `~/.qoder` 与 `~/.qoderwork`。
- **日志与元数据**：
  - 主日志：`projects/*/*.jsonl`、`sessions/**/*.jsonl`。
  - 元数据：`state.json`（及可选 `projects/*/state.json`），解析 `projects`/`workspaces`/`sessions` 字段建立 `project_key / session_id -> cwd` 映射表。
- **解析规则**：
  - 逐行解析 JSONL，提取 `role`/`type` 为 `user`/`human` 的真实用户输入（过滤 `tool_result`、system preamble、`<system-reminder>` 等框架包装），提取 `timestamp`/`createdAt`/`ts`、`sessionId`/`session_id`、`cwd`/`projectPath`/`workspace`（优先消息内字段，其次 `state.json` 映射）。
  - 提取 assistant 消息的 `model` 与用户斜杠命令/`Skill` 工具调用。
- **记忆与规则**：`$QODER_CONFIG_DIR/QODER.md`、`rules/**/*.md`、`memory/**/*.md`、`projects/*/memory/*.md`。

#### 4.2.5 Orca（Orca 托管会话与 Bot 记忆）— `scripts/adapters/orca.py`
- **标识**：`id = "orca"`，`display_name = "Orca"`，`aliases = ("orca-ide", "orca-bots")`
- **跨平台默认路径与环境变量**：
  - `ORCA_DATA_DIR`（优先）；未设置时按平台自动选择：
    - **macOS (`darwin`)**：`~/Library/Application Support/orca`
    - **Windows (`win32`)**：`%APPDATA%/orca`（其次 `%LOCALAPPDATA%/orca`）
    - **Linux**：`${XDG_DATA_HOME:-~/.local/share}/orca`（其次 `${XDG_CONFIG_HOME:-~/.config}/orca`）
  - `ORCA_BOTS_DIR`（优先）；默认 `~/.orca/bots`。
- **日志源**：
  - `<ORCA_DATA_DIR>/agy-sessions/*/brain/*/.system_generated/logs/{transcript_full.jsonl,transcript.jsonl}`。
  - 与 `AntigravityAdapter` 共享 `_agy_common.py` 解析内核：
    - 同一 `brain/<conv_id>/.system_generated/logs/` 目录优先选非空 `transcript_full.jsonl`，否则回退 `transcript.jsonl`。
    - 通过 `tool_calls` 参数（`Cwd`/`Path`/`Directory`/`CommandLine`）推断真实项目路径，忽略 `/skills/`、`/.gemini/`、`/orca/agy-sessions/`、`/orca/chat-scratch/` 内部路径。
- **Orca 自动化/派发消息过滤（高优先级准确度保障）**：
  - Orca 多 Agent 协作中，Coordinator 派发给 Worker 的 `<USER_REQUEST>` 与 Agent Mail 虽在日志中标记为 `USER_INPUT`，但并非用户手打消息！
  - 必须在 `AUTOMATED` 前缀集合中过滤以下特征（见第 5.3 节）：
    - `You are working inside Orca, a multi-agent IDE. You are a dispatched worker.`
    - `──── From: ORCA_SESSION_ID:`
    - `[Agent mail.`
    - 以及原有 `Automation: `、`Background (from the session that started this one)`、`Task (from the session that started this one)`。
- **与独立 Antigravity 的跨工具去重**：
  1. `os.path.realpath()` 级别去重（防止符号链接或 `ANTIGRAVITY_HOME` 指向 Orca 子目录）。
  2. `conv_id` 级别去重：`Reader.seen_conv_ids` 记录已处理的 AGY 对话 UUID（`brain/<conv_id>`）。若同一 `conv_id` 同时出现在 Orca 与 Antigravity 中，仅归属一次（当路径位于 `agy-sessions` 下时归属 `Orca`，否则归属 `Antigravity`），并在 `Reader.notes` 仅当实际发生去重时记录去重条数。
- **Bot 记忆发现**：
  - `~/.orca/bots/*/MEMORY.md`
  - `~/.orca/bots/*/memory/*.md`
  - `~/.orca/bots/*/SOUL.md`
  - `<ORCA_DATA_DIR>/agy-sessions/*/knowledge/**/*.md`（如存在）

---

### 4.3 Tier 2：本地只读 SQLite 原生适配器（5 个独立适配器）

> **设计说明**：将原需求中的 `CodeBuddy / Lingma` 拆分为 `CodeBuddyAdapter`（`"CodeBuddy"`）和 `LingmaAdapter`（`"Lingma"`），将 `CoPaw / OpenClaw` 拆分为 `OpenClawAdapter`（`"OpenClaw"`）和 `CoPawAdapter`（`"CoPaw"`），以便在 `--detect`、`by_agent`、`config.md` 和 `--skip-tools` 中各自精准独立呈现与开关，同时在底层复用共享解析工具。

#### 4.3.1 只读 SQLite 安全基础设施（`scripts/adapters/_sqlite_utils.py`）

严格保障 **永不写源库、永不破坏 IDE 锁、永不因 schema 漂移崩溃**：

```python
@contextlib.contextmanager
def open_readonly_sqlite(db_path: str, notes: list[str], tool_name: str):
    """
    安全只读打开 SQLite 数据库：
    1. 检查文件存在且前 16 字节符合 SQLite 魔数 b'SQLite format 3\\x00'（拦截 SQLCipher 加密库/损坏文件，避免报错噪声）。
    2. 优先使用只读 URI: file:<quoted_path>?mode=ro + PRAGMA query_only = ON，执行轻量探测查询。
    3. 若触发 OperationalError（常见于 IDE 运行中持锁、WAL/SHM 权限受限）：
       创建私有临时目录 (0o700)，复制主库及同目录 -wal / -shm 文件（若存在），
       在临时副本上以 query_only = ON 打开读取；finally 中彻底删除临时目录。
    4. 任何 DatabaseError / OSError 均捕获并向 notes 写入一行简洁诊断信息，yield None 供调用方优雅跳过。
    """
```

**通用 KV / Schema 探测与递归提取工具（供 Trae / CodeBuddy / Lingma / OpenClaw / CoPaw 复用）：**
- `list_tables(conn) -> dict[str, list[str]]`：通过 `sqlite_master` + `PRAGMA table_info(...)` 动态发现表名与列名，绝不硬编码脆弱单表假设。
- `iter_kv_json(conn, key_patterns)`：适配 VS Code `ItemTable(key, value)` / `cursorDiskKV(key, value)`，支持 `bytes`/`str` 解码（必要时尝试 `zlib`/`gzip` 解压），解析失败单条跳过。
- `extract_conversations_from_obj(obj, default_sid, default_cwd)`：递归遍历任意嵌套 JSON 对象，识别常见对话容器键（`conversations`、`sessions`、`chatSessions`、`chats`、`history`、`tabs`、`items`）与消息数组键（`messages`、`turns`、`requests`、`chatList`、`records`），提取：
  - 角色判断：支持 `role`/`type`/`sender`/`author` in `("user", "human", "question", "requester")` 或包含 `request`/`prompt` 字段的复合 turn 对象（如 VS Code Chat 的 `{message: {text: ...}, response: ...}`）。
  - 内容提取：支持纯字符串、富文本 `{text}`、`content[]` 块数组、`parts[]`。
  - 时间戳提取：支持 `timestamp`、`createdAt`、`createTime`、`sendTime`、`updatedAt`、`ts`、`time`（自动识别 ISO 字符串、秒级/毫秒级时间戳）。
  - 模型提取：`model`、`modelId`、`modelName`、`modelSlug`。

#### 4.3.2 Trae（字节 Trae IDE / Trae CN）— `scripts/adapters/trae.py`
- **标识**：`id = "trae"`，`display_name = "Trae"`，`aliases = ("trae-ide", "trae-cn", "bytedance-trae", "字节trae")`
- **路径与环境变量**：
  - `TRAE_DATA_DIR`（优先，可指向 `.../Trae` 或 `.../Trae/User`）。
  - 默认按平台扫描国际版与国内版（`Trae` 与 `Trae CN`）：
    - macOS：`~/Library/Application Support/Trae/User`、`~/Library/Application Support/Trae CN/User`
    - Windows：`%APPDATA%/Trae/User`、`%APPDATA%/Trae CN/User`
    - Linux：`~/.config/Trae/User`、`~/.config/Trae CN/User`
- **数据源与项目路径还原**：
  - 工作区数据库：`<User>/workspaceStorage/*/state.vscdb`。读取同目录 `workspace.json` 中的 `folder`（`file:///...` URI 经 `urllib.parse.unquote` 与 Windows 盘符清理还原为本地 `cwd`）。
  - 全局数据库：`<User>/globalStorage/state.vscdb`（无 `workspace.json` 时从对话内字段或回退 `"trae"` 获取项目名）。
  - `ItemTable` 过滤键：匹配 `%trae%`、`%icube%`、`%marscode%`、`%chat%`、`%session%`、`%composer%`、`%ai%`、`%agent%`（排除纯 UI 状态如 `workbench.view.*`、`workbench.panel.*`、`memento/*`）。
- **记忆与规则**：`~/.trae/rules/**/*.md`、`~/.trae/user_rules.md`、`<User>/globalStorage/**/rules/*.md`。

#### 4.3.3 CodeBuddy（腾讯 CodeBuddy IDE / 插件）— `scripts/adapters/codebuddy.py`
- **标识**：`id = "codebuddy"`，`display_name = "CodeBuddy"`，`aliases = ("tencent-codebuddy", "腾讯codebuddy", "craft")`
- **路径与环境变量**：
  - `CODEBUDDY_HOME`（默认 `~/.codebuddy`）。
  - 额外探测 IDE / VS Code 插件存储：
    - 独立 IDE：`~/Library/Application Support/CodeBuddy/User/{workspaceStorage/*,globalStorage}/state.vscdb`（及 Windows/Linux 对应目录）
    - VS Code 扩展存储：`~/Library/Application Support/Code/User/globalStorage/tencent-cloud.coding-copilot/`（仅当存在时只读检查）
- **数据源**：
  - SQLite：`~/.codebuddy/*.vscdb`（含 `codebuddy-sessions.vscdb`）、`~/.codebuddy/**/*.{db,sqlite,sqlite3}` 及上述 `state.vscdb`。
  - 明文 JSON/JSONL 回退：`~/.codebuddy/projects/**/*.jsonl`、`~/.codebuddy/sessions/**/*.json*`、`~/.codebuddy/.ai/**/*.json*`。
- **记忆与规则**：`~/.codebuddy/CODEBUDDY.md`、`~/.codebuddy/memory/**/*.md`、`~/.codebuddy/rules/**/*.md`、`~/.codebuddy/.ai/**/*.md`。

#### 4.3.4 Lingma（阿里通义灵码 IDE / 插件）— `scripts/adapters/lingma.py`
- **标识**：`id = "lingma"`，`display_name = "Lingma"`，`aliases = ("通义灵码", "tongyi-lingma", "aliyun-lingma")`
- **路径与环境变量**：
  - `LINGMA_HOME`（默认 `~/.lingma`）。
  - 额外探测独立 IDE / VS Code 扩展存储：
    - 独立 IDE：`~/Library/Application Support/Lingma/User/{workspaceStorage/*,globalStorage}/state.vscdb`（及 Windows/Linux 对应目录）
    - VS Code 扩展：`~/Library/Application Support/Code/User/globalStorage/alibaba-cloud.tongyi-lingma/`
- **数据源**：
  - SQLite：`~/.lingma/**/*.{db,sqlite,sqlite3,vscdb}` 及 IDE `state.vscdb`。
  - 明文 JSON/JSONL：`~/.lingma/sessions/**/*.json*`、`~/.lingma/chats/**/*.json*`、`~/.lingma/history/**/*.json*`。
- **记忆与规则**：`~/.lingma/LINGMA.md`、`~/.lingma/rules/**/*.md`、`~/.lingma/memory/**/*.md`。

#### 4.3.5 OpenClaw & CoPaw（开源 AI 助理框架）— `scripts/adapters/claw.py`
在 `claw.py` 中实现共享基类 `_ClawBaseAdapter` 及两个独立适配器：
- **OpenClaw**：`id = "openclaw"`，`display_name = "OpenClaw"`，`aliases = ("open-claw", "clawdbot", "moltbot")`，环境变量 `OPENCLAW_HOME`（默认 `~/.openclaw`）。
- **CoPaw**：`id = "copaw"`，`display_name = "CoPaw"`，`aliases = ("co-paw",)`，环境变量 `COPAW_HOME`（默认 `~/.copaw`）。
- **双引擎存储解析**：
  1. **SQLite 会话/转录库**：扫描 `<HOME>/**/*.{db,sqlite,sqlite3}`。动态检查表结构，支持：
     - 关系型消息表（含 `role`/`sender`、`content`/`text`/`message`、`session_id`/`conversation_id`/`thread_id`、`created_at`/`timestamp`/`ts` 等列）；
     - JSON 载荷表（含 `data`/`payload`/`state`/`messages_json` 等列，通过 `extract_conversations_from_obj` 解析）。
  2. **明文 JSONL 会话与 Checkpoint**：扫描 `agents/*/sessions/*.jsonl`、`sessions/**/*.jsonl`、`checkpoints/**/*.jsonl`、`chats/**/*.jsonl`。
     - 兼容 OpenClaw/CoPaw 的消息事件格式（`type == "message"` + `message.role == "user"`，或直接 `role == "user"`，过滤 `tool`/`system`/heartbeat/cron 自动化消息）。
- **记忆与规则**：`<HOME>/MEMORY.md`、`<HOME>/SOUL.md`、`<HOME>/AGENTS.md`、`<HOME>/memory/**/*.md`、`<HOME>/workspace/MEMORY.md`、`<HOME>/agents/*/memory/**/*.md`。

---

### 4.4 Tier 3：统一本地导入适配器（`scripts/adapters/imports.py`）

针对云端同步、客户端缓存加密或仅支持手动导出的通用 AI 产品，提供统一、零报错、真实工具名还原的本地导入机制。

- **标识**：`id = "imports"`，`display_name = "Local Imports"`，`aliases = ("import", "cloud", "exports")`
- **目录与环境变量**：`WRAPPED_IMPORTS_DIR`（默认 `~/.config/wrapped/imports`，即 `<STATE>/imports`）。
- **容错基线**：目录不存在或目录为空时，**零报错**，`detect()` 返回 `None`，`collect()` 返回 `{'files': 0, 'read': 0, 'providers': {}}`。

#### 4.4.1 内置 Provider 规范名与识别规则

| 规范工具名（写入 `by_agent` / 快照） | 文件夹 / 文件名关键词别名 | 结构嗅探特征（Auto-Sniff） |
|---|---|---|
| `Doubao` | `doubao`, `豆包`, `ciciai` | JSON 顶层含 `provider: "doubao"` 或消息角色含 `豆包` |
| `Yuanbao` | `yuanbao`, `元宝`, `腾讯元宝`, `hunyuan` | JSON 顶层含 `provider: "yuanbao"` 或消息角色含 `元宝`/`腾讯元宝` |
| `DeepSeek` | `deepseek`, `深度求索` | 含 `mapping` + `fragments`（`REQUEST`/`RESPONSE`）或 `inserted_at` / `chat_session_id` |
| `Kimi Web` | `kimi`, `kimi-web`, `kimi_web`, `kimiweb`, `kimi-app`, `月之暗面` | 注意：`imports/kimi/` 固定映射为 `Kimi Web`，与本地 `Kimi CLI` 明确区分 |
| `Zhipu Qingyan` | `zhipu`, `chatglm`, `qingyan`, `智谱`, `智谱清言`, `glm` | JSON 含 `provider: "zhipu"` 或角色含 `智谱`/`清言` |
| `Ernie` | `ernie`, `wenxin`, `yiyan`, `文心`, `文心一言`, `baidu` | JSON 含 `provider: "ernie"` 或角色含 `文心一言` |
| `ChatGPT Web` | `chatgpt`, `chatgpt-web`, `openai`, `gpt` | OpenAI 导出特征：列表元素含 `mapping` 字典且节点含 `message.author.role` + `create_time` |
| `Claude Web` | `claude`, `claude-web`, `anthropic`, `claude-ai` | Anthropic 导出特征：列表元素含 `uuid` + `chat_messages`（`sender: "human"\|"assistant"`） |
| `<Custom>` / `Imported Chat` | 任意其他子目录名 `imports/<name>/`（首字母规范化） | 根目录未命中任何已知特征的通用文件归入 `Imported Chat` |

**Provider 决议优先级（确定性顺序）：**
1. **一级子目录名**（如 `imports/doubao/2026-12.md` -> `Doubao`）；
2. **JSON Schema 自动嗅探**（如直接放在 `imports/conversations.json` 根目录下的 OpenAI / Anthropic / DeepSeek 导出，自动识别为 `ChatGPT Web` / `Claude Web` / `DeepSeek`）；
3. **文件名前缀/关键词嗅探**（如 `imports/yuanbao_2026.txt` -> `Yuanbao`）；
4. **回退**：若在未识别子目录中取子目录名，若在根目录则取 `"Imported Chat"`。

#### 4.4.2 多格式解析器规范（支持 `.json`、`.jsonl`、`.md`、`.markdown`、`.txt`）

1. **OpenAI ChatGPT 导出 JSON（`conversations.json`）**：
   - 遍历每个对话对象的 `mapping` 节点字典，按 `create_time` 排序，按节点 `id` 去重。
   - 仅收集 `author.role == "user"` 且 `content.parts` 提取出非空文本的消息；排除 `is_visually_hidden_from_conversation`。
   - 从 assistant 节点的 `metadata.model_slug` 收集模型名。
   - `sid = conv.get("conversation_id") or conv.get("id") or f"{filename}:{idx}"`；项目名统一归为 `NO_PROJECT`（或对话标题分组留给 `--chats` 主题聚类，避免把每条对话标题当成代码项目污染 `projects` 榜！具体规则：Tier 3 云端聊天若无明确 `cwd`/`project` 字段，统一记为 `NO_PROJECT`）。
2. **Anthropic Claude Web 导出 JSON（`conversations.json`）**：
   - 遍历对话数组，读取 `chat_messages` 中 `sender == "human"` 的条目；文本取 `text` 或 `content[].text`；时间取 `created_at`（缺省回退对话 `created_at`）。
3. **DeepSeek 导出 JSON**：
   - 支持树形 `mapping`（遍历节点 `message.fragments`，`type == "REQUEST"` 或 `role == "USER"`，时间取 `inserted_at`）以及扁平 `messages` 数组格式。
4. **通用 JSON / JSONL 对话数组**：
   - 支持顶层为 `[conversation, ...]`、`{"conversations": [...]}`、`{"chats": [...]}`、`{"data": [...]}`、单对象 `{"messages": [...]}` 以及逐行 JSONL。
   - 用户角色集合：`{"user", "human", "me", "question", "用户", "我", "提问"}`。
5. **Markdown 对话转录（`.md` / `.markdown`）**：
   - 状态机逐行切分轮次：
     - 用户轮次起始正则：
       - `^#{1,6}\s*(?:User|Human|Me|You|Prompt|Q|用户|我|提问)(?:\s*[:：\-—]|\s*\[|\s*$)`
       - `^\*{2}(?:User|Human|Me|You|用户|我)\*{2}\s*[:：]?`
       - `^(?:User|Human|用户|我)\s*[:：]\s*(.*)$`
     - 助手轮次起始正则（终止当前用户轮次）：
       - `^#{1,6}\s*(?:Assistant|AI|Bot|Model|Answer|A|ChatGPT|Claude|DeepSeek|Doubao|Yuanbao|Kimi|Zhipu|Ernie|助手|回答|豆包|元宝|腾讯元宝|智谱|清言|文心一言)\b`
       - `^\*{2}(?:Assistant|AI|ChatGPT|Claude|DeepSeek|豆包|元宝|Kimi|智谱清言|文心一言|助手)\*{2}\s*[:：]?`
       - `^(?:Assistant|AI|ChatGPT|Claude|DeepSeek|豆包|元宝|Kimi|智谱清言|文心一言|助手)\s*[:：]`
   - 时间解析优先级：
     1. 轮次标题行内时间戳（支持 `2026-12-01 14:30(:00)`、`2026/12/01 14:30`、ISO-8601）；
     2. YAML Frontmatter `date:` / `created_at:`（`time_precise=False` 若仅到日）；
     3. 文件名中的日期（如 `2026-12-15`）或文件 `mtime`（`time_precise=False`）。
6. **纯文本转录（`.txt`）**：
   - 支持 `[2026-12-01 09:30] 用户：...` / `User: ...` / `豆包：...` 轮次前缀状态机，与 Markdown 共享时间戳回退策略。
   - 当某 Provider 有消息使用 `mtime`/文件名日期回退时，传 `time_precise=False`（不计入 24 小时柱状图），并在 `reader.notes` 附加一条清晰提示：
     `"{provider}: {n} imported messages lacked message-level timestamps and used file date fallback (excluded from hourly chart)."`

#### 4.4.3 `--detect` 与 `--skip-tools` 集成

- `--detect` 当 `WRAPPED_IMPORTS_DIR` 下存在可识别文件时输出：
  ```json
  "imports": {
    "installed": true,
    "dir": "~/.config/wrapped/imports",
    "files": 4,
    "providers": {
      "Doubao": { "files": 2, "oldest": "2026-11-03", "newest": "2026-12-28" },
      "ChatGPT Web": { "files": 1, "oldest": "2026-01-14", "newest": "2026-12-20" },
      "DeepSeek": { "files": 1, "oldest": "2026-12-01", "newest": "2026-12-30" }
    }
  }
  ```
- `--skip-tools` 支持：
  - `--skip-tools doubao`：仅跳过 `Doubao`，其他导入源正常统计；
  - `--skip-tools imports`：跳过全部 Tier 3 导入源。

---

## 5. 跨切面工程规范（CLI、输出 Schema、快照、去重、中文本地化）

### 5.1 CLI 契约（100% 向后兼容）

保留 `sessions.py` 全部既有参数与行为：

```text
--detect
--period <YYYY|YYYY-MM|month|year|mtd|ytd>
--git
--no-save
--skip-projects <comma-list>
--skip-tools <comma-list>       # 升级：支持全部 15 个适配器及 Tier 3 Provider 的规范名/id/别名
--count <WORD1|WORD2>           # 升级：支持中文与英文混合匹配、中文长粘贴过滤
--messages <FILE>
--from <FILE>
--chats <FILE>
--themes <CHATS> <LABELS>
--timezone <IANA_TZ>
```

### 5.2 `--detect` 输出 Schema（兼容扩展）

```json
{
  "claude_code": { "...": "与原版完全一致" },
  "codex": { "...": "与原版完全一致" },
  "antigravity": { "...": "与原版完全一致" },
  "gemini_cli": { "...": "与原版完全一致" },
  "workbuddy": null,
  "qwen_code": null,
  "kimi_code": null,
  "qoder": null,
  "orca": {
    "installed": true,
    "sessions": 18,
    "memory_files_count": 3,
    "memory_files": ["~/.orca/bots/helper/MEMORY.md"],
    "instruction_file": "~/.orca/bots/helper/SOUL.md",
    "oldest": "2026-11-01",
    "newest": "2026-12-31"
  },
  "trae": null,
  "codebuddy": null,
  "lingma": null,
  "openclaw": null,
  "copaw": null,
  "imports": null,
  "detected_tools": ["Claude Code", "Codex", "Orca"],
  "saved_months": ["2026-11", "2026-12"],
  "saved_plans": [{ "for": "2027", "file": "~/.config/wrapped/history/2026.json" }],
  "config": true,
  "computer_timezone": "Asia/Shanghai",
  "saved_timezone": "Asia/Shanghai",
  "bootstrap_defaults": {
    "name": "Alice",
    "name_source": "git_config",
    "timezone": "Asia/Shanghai",
    "timezone_source": "computer_clock",
    "scope": "work and personal",
    "people": "first names"
  }
}
```

**`bootstrap_defaults.name` 推断逻辑（纯本地只读，无外网）：**
1. 读取 `git config --global user.name`（timeout 2s，失败静默跳过）：若包含空格且首段为拉丁字母，取首段作为 first name；若为纯中文姓名（2–4 个汉字），保留原名；
2. 否则回退 `os.environ.get('USER')` / `os.environ.get('USERNAME')`；
3. 否则回退 `"You"`。

### 5.3 快照兼容、命名空间与去重设计

1. **快照版本决策：继续保持 `v: 3` 完全兼容（不强升破坏性 v4）**
   - 原因：现有 v3 结构 `{"v": 3, "tools": { "<tool_display_name>": { "prompts": N, "timezone": "...", "projects": { "<proj>": bucket } } }}` 本身即按工具名称动态分桶，天然支持任意数量的新增工具与 Tier 3 Provider（如 `"WorkBuddy"`、`"Trae"`、`"Doubao"`）。
   - 保持 `v: 3` 可实现：
     - 老用户的 v1 / v2 / v3 历史月度快照零迁移、零丢失直接读取合并；
     - 即使偶发混用旧版脚本，也不会因版本号不识别而拒绝读取快照。
   - **唯一边界注意**：对于 `time_precise=False` 的导入消息，不累加 `hours[t.hour]`，该行为仅影响 `hours` 数组值，完全不改变 v3 schema 结构。

2. **跨工具 Session ID 命名空间与模型 ID 前缀**：
   - `Reader.prompt` 已使用 `f"{agent}:{sid}"` 作为全局会话 ID，不同工具即使 UUID 相同也不会冲突。
   - `Reader.model` 统一使用 `f"{adapter.id}:{sid}"`（如 `wb:<sid>`, `qw:<sid>`, `km:<sid>`, `qd:<sid>`, `oc:<sid>`, `tr:<sid>`, `cb:<sid>`, `lm:<sid>`, `ocl:<sid>`, `cp:<sid>`, `imp:<provider>:<sid>`），避免不同工具的 session 在 `models[model_name]` 集合中意外碰撞。

3. **Antigravity ↔ Orca 跨工具去重**：
   - `Reader` 维护 `seen_realpaths: set[str]` 和 `seen_agy_convs: set[str]`。
   - 同一物理文件（经 `os.path.realpath`）只解析一次。
   - 当 `Antigravity` 和 `Orca` 均扫描到同一 `brain/<conv_id>`：
     - 在 `sessions.py` 调度顺序中先执行 `OrcaAdapter` 再执行 `AntigravityAdapter`（因为 Orca 路径特征 `agy-sessions` 明确归属 Orca，独立 Antigravity 位于 `~/.gemini/antigravity*`）。
     - 若某 `conv_id` 已被 `Orca` 记录在 `reader.seen_agy_convs`，`AntigravityAdapter` 跳过该对话，防止双倍计数。

4. **自动化 / 子 Agent / 派发消息过滤清单（`AUTOMATED`）**：
   保留原有过滤前缀并新增 Orca/多 Agent 协作过滤前缀：
   ```python
   AUTOMATED = (
       'Automation: ',
       'Background (from the session that started this one)',
       'Task (from the session that started this one)',
       'You are working inside Orca, a multi-agent IDE. You are a dispatched worker.',
       '──── From: ORCA_SESSION_ID:',
       '[Agent mail.',
       'Heartbeat:',
   )
   ```

### 5.4 `config.md` 扩展解析规范

`settings()` 升级要点：
- 兼容原版与新增工具的勾选格式：
  ```md
  - [ ] WorkBuddy logs (~/.workbuddy/projects)
  - [ ] Trae logs (~/Library/Application Support/Trae)
  - [ ] Doubao imports (~/.config/wrapped/imports/doubao)
  - [ ] Local Imports (~/.config/wrapped/imports)
  ```
- 对每条未勾选行 `- [ ] <line>`：
  1. 去掉括号内路径说明 `head = line.split('(')[0].strip()`；
  2. 若包含 `memory` / `memories` / `记忆`，跳过日志屏蔽（记入 `out['memory_off']`）；
  3. 若 `head.lower().startswith('git commits')`，置 `out['git'] = False`；
  4. 去除尾部 `logs` / `imports` / `sessions` / `日志` / `导入` 后调用注册表 `resolve_tool_name(stem)`，命中则加入 `out['off']`。

### 5.5 中文本地化统计修复（`sessions.py` 关键修复）

基线 `sessions.py` 存在 3 处中文失效 Bug，必须在本次一并修复：

1. **`Counter` 词频匹配（`--count`）**：
   - **基线缺陷**：`(?<!\w)(?:%s)(?!\w)` 在 Python 3 中将汉字视为 `\w`，导致 `--count "太长了|精简"` 无法匹配 `"这段回答太长了，精简一下"`。
   - **修复方案**：拆解 `|` 分隔的每个候选词 `w`：
     - 若包含 CJK 字符（`re.search(r'[\u4e00-\u9fff]', w)`），直接按字面正则匹配（不加 `\w` 边界）；
     - 否则保持 `(?<![A-Za-z0-9_])...(?![A-Za-z0-9_])` 全词边界匹配。
2. **`Counter.add` 长粘贴过滤**：
   - **基线缺陷**：仅判断 `len(text.split()) > 100`，无空格的 2,000 字中文大段粘贴仅算 1 个词而不会被过滤。
   - **修复方案**：新增 `effective_word_count(text)`：`len(re.findall(r'[A-Za-z0-9_]+', text)) + len(re.findall(r'[\u4e00-\u9fff]', text)) // 2`，当 `> LONG (100)` 时归入 `left_out_long_messages`。
3. **`phrase(text)` 高频短语提取（`repeated_phrases`）**：
   - **基线缺陷**：英文按空格分词要求 `2 <= len(t) <= 6`，中文短句如 `"继续"`、`"帮我精简一下"`、`"再检查一遍"` 被全部丢弃。
   - **修复方案**：若文本含 CJK 字符，去除标点与多余空白后，若总长度满足 `2 <= len(compact) <= 18` 且非纯数字/路径，则保留为有效高频短语；纯英文保持原 `2 <= len(t) <= 6` 规则。

---

## 6. 隐私、安全与 `build.py` / `template.html` 精确改造

### 6.1 隐私与安全硬性红线

1. **严格只读**：`sessions.py` 与所有适配器仅读取源日志、配置与 SQLite；唯一允许写入的路径为：
   - `~/.config/wrapped/config.md`（首次自动引导）
   - `~/.config/wrapped/history/sessions/<YYYY-MM>.json`（月度计数快照，不含任何原文）
   - `~/.config/wrapped/history/<period>.json`（`build.py` 归档数据）
   - `~/wrapped/wrapped-<period>.html`（最终报告页）
   - `mktemp -d` 私有临时目录（`0o700`，运行结束立即清理）
2. **零外网请求**：禁止使用 `urllib.request` / `http.client` / `socket` 发起任何网络调用。
3. **测试与文档脱敏**：`docs/` 与 `tests/` 中严禁出现任何真实用户的聊天记录、姓名、路径、邮箱或账号，所有 fixtures 均由合成数据动态生成。

### 6.2 `scripts/build.py` 精确改造清单

1. **多语言月份 `slug(d)` 与 `check(d)` 兼容**：
   - 现状冲突：`slug(d)` 仅支持 `strptime(label, '%B %Y')`，中文 `"2026年12月"` 或 ISO `"2026-12"` 会直接报错终止构建！
   - 改造后的 `slug(d)` 解析顺序（当 `kind == 'month'`）：
     1. `re.fullmatch(r'(\d{4})-(\d{1,2})', label)` -> `f'{y:04d}-{m:02d}'`
     2. `re.fullmatch(r'(\d{4})\s*年\s*(\d{1,2})\s*月', label)` -> `f'{y:04d}-{m:02d}'`
     3. `dt.datetime.strptime(label, '%B %Y')` 或 `'%b %Y'` -> `strftime('%Y-%m')`
     4. 校验月份在 `1..12` 范围内；失败时给出清晰错误信息：`for a month, "label" must look like "December 2026", "2026-12", or "2026年12月"`。
2. **CJK 感知的 `quote.text` 长度告警**：
   - 若含 CJK 字符，按 `effective_word_count(q) > 25`（约 40–50 汉字或混合表达）发出 warning；纯英文保留 `len(q.split()) > 20`。
3. **增强 `private_things(s)` PII 与密钥检测**：
   - **修复中文紧邻手机号漏检 Bug**：将 `PHONE_RE` 边界从 `(?<![\w.-])` 改为 ASCII 边界 `(?<![A-Za-z0-9._-])` 和 `(?![A-Za-z0-9_-])`，避免 `"电话〈合成手机号〉"` 因汉字属于 `\w` 而逃逸。
   - **新增中国大陆手机号正则**：`(?<!\d)(?:\+?86[\s-]?)?1[3-9]\d[\s-]?\d{4}[\s-]?\d{4}(?!\d)`。
   - **新增中国 18 位身份证号正则**：`(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)`（报 `'what looks like an ID number'`）。
   - **扩展 `SECRET_RE` 覆盖国产/主流云与模型密钥**：
     - Aliyun AccessKey：`r'\bLTAI[A-Za-z0-9]{12,24}\b'`
     - Tencent Cloud SecretId：`r'\bAKID[A-Za-z0-9]{20,40}\b'`
     - DashScope / DeepSeek / Moonshot / OpenAI 通用 `sk-`：`r'\bsk-[A-Za-z0-9_-]{20,}\b'`（原正则要求必须含数字，部分 hex/随机 key 或不同前缀需兼容）
     - Zhipu 复合 Key：`r'\b[0-9a-f]{32}\.[A-Za-z0-9]{16}\b'`
     - Bearer Token：`r'\bBearer\s+[A-Za-z0-9._-]{24,}\b'`
   - 保持对日期（`2026-12-31`）与年份序列（`2025-2026`）的误报豁免。

### 6.3 `assets/template.html` 极小范围升级（Skill 构建期一次性修改）

> **原则区分**：Agent 在**运行时**执行 `/wrapped` 依然严禁修改 `template.html` 代码；以下 5 处改动属于本次 **Skill 重建期**的一次性模板升级，不改变页面视觉、WebGL 翻页与卡片体系。

| 位置 | 现状冲突 | 精确升级方案 |
|---|---|---|
| `<script id="make-mine-recipe">`（L555-680） | Step 0/2 要求向用户提问 3 个问题并等待；Step 1b 仅列 4 个工具 | 更新文案为零交互流程、列出全量多 Agent 与本地导入源、明确 `goal.source: "guess"` 与纯证据推断 `energy`/`loves` 规则。 |
| `#how` 弹窗与 `PROMPT` 常量（L541-553, L868） | 文案写 `"Answer three quick questions"` 与等待回答 | 改为零交互一键生成描述，并更新工具列表。 |
| 计划卡片 `loves` 前缀（L1265） | 固定渲染 `You said you love: ${esc(loves)}`（零交互下未提问会显得生硬失实） | 当 `GOAL && GOAL.source === 'guess'` 时渲染 `What seems to fuel you: ${esc(loves)}`，否则保持 `You said you love: ${esc(loves)}`。 |
| `stopParts` 分句函数（L1283） | 仅按英文 `'. '` 拆分粗体标题与解释，中文 `'。'` 会导致整句全粗 | 升级为优先匹配 `'. '` 或 `'。'`（保留中英文均能正确加粗首句）。 |
| `wrapText` 分享图 Canvas 换行（L1303） | 仅按 `\s+` 空格分词，中文长句在分享 PNG 中不会自动换行而溢出画布 | 当单个分词宽度超过 `maxW`（如无空格中文字符串）时，按字符逐字折行，英文按单词折行保持不变。 |

---

## 7. 打包、安装与上游共存方案

为避免覆盖用户的上游安装 `~/.agents/skills/wrapped/`，在 `./README.md` 中明确提供两种安装方式：

1. **并行安装（推荐，独立技能名不冲突）**：
   - 将本仓库的 `skills/wrapped` 软链接为独立名称（如 `wrapped-auto`）到目标客户端的 Skills 目录：
     - `~/.gemini/config/skills/wrapped-auto`
     - `~/.claude/skills/wrapped-auto`
     - `~/.codex/skills/wrapped-auto`
   - 若用户希望以 `/wrapped-auto` 独立触发，仅需按需调整软链接名；本仓库内 `SKILL.md` 保持 `name: wrapped` 以兼容标准触发。
2. **本地覆盖安装**：
   - 直接将 `./skills/wrapped` 链接至用户高优先级本地 Skills 目录（如项目级 `.agents/skills/wrapped` 或对应 Agent 的用户目录），上游副本保持不动。
3. **Tier 3 云端聊天导入指南（写入 `README.md` 与 `reference.md`）**：
   - 展示标准目录树示例：
     ```text
     ~/.config/wrapped/imports/
     ├── doubao/          # 豆包导出的 .json / .md / .txt
     ├── yuanbao/         # 腾讯元宝导出
     ├── deepseek/        # DeepSeek 导出 conversations.json
     ├── kimi/            # Kimi Web/App 导出（自动标记为 Kimi Web）
     ├── zhipu/           # 智谱清言导出
     ├── ernie/           # 文心一言导出
     ├── chatgpt/         # ChatGPT Web conversations.json
     └── claude-web/      # Claude Web conversations.json
     ```

---

## 8. Codex 分阶段实施清单（File-by-File）

建议 Codex 按以下 5 个顺序批次实施，每批完成后立即跑通对应单测：

### 批次 1：基础设施与 Core 4 迁移重构
- **新增** `skills/wrapped/scripts/adapters/base.py`：动态路径函数（`get_home()`, `get_state_dir()`, `get_snap_dir()`）、`BaseAdapter`、`DetectedTool`、公共工具函数（`local`, `slashes`, `short_path`, `is_temp`, `skipped`, `project_root`, `proj`, `infer_project_from_command`, `infer_project_from_path`, `infer_repo_root_from_path`, `list_md_files`, `first_time`, `effective_word_count`, `phrase`, `AUTOMATED`, `BUILTIN_CMDS` 等）。
- **新增** `skills/wrapped/scripts/adapters/_agy_common.py`：提取 Antigravity/Orca 共享的 `transcript_full.jsonl` 优先解析器与目录扫描函数。
- **新增** `skills/wrapped/scripts/adapters/_sqlite_utils.py`：只读 SQLite 安全打开器（含魔数校验 + WAL 临时副本回退 + 异常诊断）与 KV/嵌套 JSON 递归对话提取器。
- **新增** `skills/wrapped/scripts/adapters/{claude_code,codex,antigravity,gemini_cli}.py`：将原版 4 个工具迁移为标准 Adapter，Antigravity 增强支持 `transcript_full.jsonl`。

### 批次 2：Tier 1 / Tier 2 / Tier 3 全部新适配器
- **新增** `skills/wrapped/scripts/adapters/workbuddy.py`
- **新增** `skills/wrapped/scripts/adapters/qwen_code.py`
- **新增** `skills/wrapped/scripts/adapters/kimi_code.py`
- **新增** `skills/wrapped/scripts/adapters/qoder.py`
- **新增** `skills/wrapped/scripts/adapters/orca.py`
- **新增** `skills/wrapped/scripts/adapters/trae.py`
- **新增** `skills/wrapped/scripts/adapters/codebuddy.py`
- **新增** `skills/wrapped/scripts/adapters/lingma.py`
- **新增** `skills/wrapped/scripts/adapters/claw.py`（含 `OpenClawAdapter` & `CoPawAdapter`）
- **新增** `skills/wrapped/scripts/adapters/imports.py`（含 8+ 云端 Provider 识别与 6 种格式解析器）
- **新增** `skills/wrapped/scripts/adapters/__init__.py`（注册表、别名表、`resolve_tool_name()`、`all_adapters()`）

### 批次 3：`sessions.py` 编排器与 `build.py` 升级
- **修改** `skills/wrapped/scripts/sessions.py`：
  - 接入注册表驱动 `--detect`、`collect()`、`discover_cwds()`、`settings()`、`--skip-tools`；
  - `Reader.prompt` 新增 `time_precise=True`、跨工具 `seen_realpaths`/`seen_agy_convs`；
  - 升级 `Counter` 与 `phrase` 支持中文；
  - 新增 `bootstrap_defaults` 与 `detected_tools` 到 `--detect` 输出；
  - 保持 v1/v2/v3 快照完全兼容。
- **修改** `skills/wrapped/scripts/build.py`：
  - 升级 `slug(d)` 与 `check(d)` 支持中英文及 ISO 月份标签；
  - 升级 `quote` 长度检查支持中文；
  - 升级 `private_things(s)` 修复中文紧邻手机号漏检，新增中国手机号、身份证号与国产/主流密钥拦截。

### 批次 4：Skill 文档、模板与项目 README
- **修改** `skills/wrapped/SKILL.md`
- **修改** `skills/wrapped/reference.md`
- **修改** `skills/wrapped/eval.md`
- **修改** `skills/wrapped/agents/openai.yaml`
- **修改** `skills/wrapped/assets/template.html`（仅限第 6.3 节列出的 5 处精确改动）
- **新增** `README.md`

### 批次 5：全量自动化测试套件与验收
- **新增** `tests/__init__.py`、`tests/helpers.py` 及 6 个测试模块；
- 运行 `python3 -m unittest discover -s tests -v`（全部通过，0 skip / 0 error）；
- 运行 `python3 skills/wrapped/scripts/build.py --sample --out <tmp>/example.html` 端到端冒烟验证。

---

## 9. 自动化测试方案（`unittest` + 合成 Fixtures）

### 9.1 测试隔离机制（`tests/helpers.py`）

- 提供上下文管理器 `IsolatedEnv()`：
  - 创建临时根目录 `tmp_home`，通过 `unittest.mock.patch.dict(os.environ, ...)` 重定向 `HOME`、`XDG_CONFIG_HOME` 及全部 16 个工具环境变量到临时空子目录（确保绝不读取真实宿主机日志！）。
  - 提供便捷构造器：`write_jsonl(path, records)`、`write_json(path, obj)`、`create_sqlite_db(path, ddl_list, inserts)`、`create_vscdb(path, kv_dict, workspace_folder=None)`、`run_sessions_cli(*args)`、`run_build_cli(*args)`。

### 9.2 逐模块测试用例矩阵

| 测试文件 | 必须覆盖的测试点 |
|---|---|
| `tests/test_core_adapters.py` | 1) **Claude Code**：正常对话、sidechain/meta/tool_result/builtin 过滤、`Skill` 与 `model` 提取、`history.jsonl` 回退不重复计数、`cleanupPeriodDays` 检测；<br>2) **Codex**：`sessions/*.jsonl`、3 秒 fork 窗口去重、`parent_thread_id`/`source=='exec'` 过滤、`history.jsonl` 回退；<br>3) **Antigravity**：同目录同时存在 `transcript.jsonl` 和 `transcript_full.jsonl` 时仅读 `transcript_full.jsonl`（不双倍计数），仅存在 `transcript.jsonl` 时正常回退，技能与项目路径推断；<br>4) **Gemini CLI**：`.json` 单文件、`.jsonl` 带 `$set` 增量合并、`logs.json` 回退、`.project_root` 映射。 |
| `tests/test_tier1_adapters.py` | 1) **WorkBuddy**：`projects/**/*.jsonl` + `sessions.json` + 可选只读 `workbuddy.db` + 记忆发现；<br>2) **Qwen Code**：现代 `projects/*/chats/*.jsonl` + `archive/*.jsonl` + 旧版 `tmp/*/logs.json` 并存无重复；<br>3) **Kimi CLI**：`wire.jsonl` 优先且不与 `context.jsonl` 重复；仅存 `context.jsonl` 时正常回退并触发 `time_precise=False`（当无时间戳时）+ `state.json` 路径还原；<br>4) **Qoder**：`projects/*/*.jsonl` + `state.json` 映射 + 记忆发现；<br>5) **Orca**：`agy-sessions/*/brain/*/` 读取、`transcript_full.jsonl` 优先、派发 Worker 与 `[Agent mail.` 过滤、与独立 Antigravity 共享同 `conv_id` 时精确去重、`~/.orca/bots/*/MEMORY.md` & `SOUL.md` 发现。 |
| `tests/test_tier2_sqlite_adapters.py` | 1) **`_sqlite_utils` 安全性**：验证不修改源库 mtime/inode；模拟 WAL 模式与持锁数据库触发临时副本只读回退且清理临时目录；损坏/非 SQLite 假文件优雅跳过并记录 note；<br>2) **Trae**：`workspaceStorage/*/state.vscdb` + `workspace.json` (`file://` URI 解码) + 未知 schema 容错；<br>3) **CodeBuddy**：`codebuddy-sessions.vscdb` + JSONL 回退 + `CODEBUDDY.md`；<br>4) **Lingma**：SQLite DB + JSONL 回退 + `LINGMA.md`；<br>5) **OpenClaw & CoPaw**：各自独立识别（`by_agent` 分别出现 `"OpenClaw"` 与 `"CoPaw"`）、SQLite + `.jsonl` checkpoint 混合读取、`MEMORY.md`/`SOUL.md` 发现。 |
| `tests/test_tier3_imports.py` | 1) 空目录/不存在目录零报错；<br>2) **Provider 识别**：验证子目录（`doubao`、`yuanbao`、`deepseek`、`kimi` -> `Kimi Web`、`zhipu` -> `Zhipu Qingyan`、`ernie` -> `Ernie`、`chatgpt` -> `ChatGPT Web`、`claude-web` -> `Claude Web`、自定义目录）、根目录 Schema 自动嗅探（OpenAI/Anthropic/DeepSeek）、文件名前缀识别；<br>3) **6 种格式解析**：OpenAI `mapping`、Anthropic `chat_messages`、DeepSeek `fragments`、通用 JSON/JSONL、中英双语 Markdown（`## User`/`**用户**`/`**豆包**`）、纯文本转录；<br>4) 无时间戳 `mtime` 回退时 `hours_0_to_100` 全 0（未污染时段图）且 `notes` 包含说明；<br>5) `--skip-tools doubao` 单独禁用与 `--skip-tools imports` 全部禁用；<br>6) `--detect` 正确列出各 Provider 文件数与时间跨度。 |
| `tests/test_sessions_pipeline.py` | 1) `--detect` 保持全部旧字段兼容并输出 `bootstrap_defaults` 与 `detected_tools`；<br>2) `config.md` 解析（跳过目录、禁用任意新旧工具与导入 Provider、禁用 git、时区）；<br>3) v2/v3 快照读取、合并、日志删除后从快照恢复、跨时区边界保护；<br>4) 中英文 `--count` / `--from`（验证汉字相邻不失效 + 中文长粘贴过滤）与中英文 `repeated_phrases`；<br>5) `--chats` 与 `--themes` 百分比加总精确等于 100；<br>6) `--git` 通过新建临时 git 仓库与 worktree 验证多适配器 `discover_cwds()` 汇总与去重。 |
| `tests/test_build_and_zero_interaction.py` | 1) `build.py` 支持 `"December 2026"`、`"2026-12"`、`"2026年12月"` 三种月度标签并生成正确 `wrapped-2026-12.html`；<br>2) 隐私拦截测试：邮箱、美式电话、**中文紧邻手机号**（如 `"联系〈合成手机号〉"`）、18 位身份证号、OpenAI/Anthropic/GitHub/Aliyun(`LTAI...`)/Tencent(`AKID...`)/JWT/PEM 私钥均被阻止，而日期 `2026-12-31` 不误报；<br>3) `build.py --sample` 与中文数据页面生成，验证 `</script>` 被转义且 `wrap-data` 可反序列化；<br>4) 零交互文档合规静态断言：验证 `SKILL.md`、`eval.md`、`agents/openai.yaml` 与 `template.html` recipe 不再包含原版 3 问欢迎词、`cleanupPeriodDays` 追问或月度定时任务追问。 |

---

## 10. Codex 实现必查边界条件（Edge Cases Checklist）

1. **禁止模块级固化环境变量**：任何文件不得在顶层写死 `CLAUDE_DIR = os.environ.get(...)` 供后续函数直接引用而无法在测试中切换；必须改为动态函数调用（如 `claude_dir()`、`state_dir()`）。
2. **`ProcessPoolExecutor` 与 macOS `spawn`**：子进程不会继承主进程修改的全局变量（如 `TZ`、`os.environ` 某些变更）；工作函数必须显式接收 `tz` 与解析所需参数，并保证仅在主进程回放 `Reader` 统计。
3. **Antigravity / Orca 同目录双文件防翻倍**：同一 `brain/<conv_id>/.system_generated/logs/` 同时存在 `transcript.jsonl` 和 `transcript_full.jsonl` 是常态，必须目录级去重优先取 `transcript_full.jsonl`。
4. **Kimi CLI 双文件防翻倍**：同一会话目录同时存在 `wire.jsonl` 和 `context.jsonl` 也是常态，必须会话级去重优先取 `wire.jsonl`。
5. **SQLite 锁与加密库防护**：Trae / CodeBuddy / Lingma 在 IDE 打开时会持有 WAL 锁，且部分客户端可能存在加密 DB 或损坏文件；必须先校验 16 字节 SQLite 文件头，再用 `?mode=ro` -> 失败转私有临时目录复制主库+`-wal`+`-shm` 只读打开，绝不直接写入或修改源文件。
6. **Orca 派发消息防污染**：Orca Worker 会话的初始提示词与 Agent Mail 属于系统编排注入，绝不能计入 `prompts_you_typed` 和 `repeated_phrases`。
7. **Tier 3 导出与小时图防失真**：批量导出的 Markdown/TXT 若无逐条时间戳，仅用 `mtime` 定位所属日期/月份，务必设置 `time_precise=False` 排除在 24 小时柱状图之外。
8. **中文正则边界陷阱**：Python 3 中 `\w` 匹配汉字，因此 `sessions.py` 的 `--count` 与 `build.py` 的 `PHONE_RE` 均不可盲目依赖 `\w` 边界，必须按第 5.5 节与第 6.2 节规范区分处理。
9. **文件权限与清理**：自动生成的 `config.md`、快照、历史 JSON、输出 HTML 必须保持 `0o600`（目录 `0o700`）；SQLite 临时副本目录必须在 `finally` 块中无条件删除。
10. **绝不触碰外部目录**：全程仅修改 `.` 内文件，不触碰 `~/.agents/skills/wrapped/`，不执行 `git init`。
