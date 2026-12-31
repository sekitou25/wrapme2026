请用已有权限将 https://github.com/sekitou25/wrapme2026 的 main 分支完整下载到独立临时目录，先检查 skills/wrapped/SKILL.md 和脚本，再按说明用本机 Python 离线只读分析我已授权的本地 AI 会话和导出，按本机时区生成并打开或交付《WrapMe 2026 · 这一年，AI 眼里的你》八页单文件 HTML，不安装、不上传、不追问，受限时说明原因。

# WrapMe 2026 · 这一年，AI 眼里的你

复制第一段给有文件与命令能力的 Agent。它需要已获授权的仓库下载权限、用户本机的 Python 3.9+ 和可读的本地记录。下载使用 [main 分支](https://github.com/sekitou25/wrapme2026/tree/main)，不保证匿名访问。没有仓库权限时停止下载，已持有完整可信副本时可直接从 [技能入口](skills/wrapped/SKILL.md) 开始。无需安装插件或第三方 Python 包。

**先看样子**　把 [合成示例](examples/wrapped-demo.html) 下载到本机后用浏览器打开。它用 1,284 条合成输入、234 段会话、215 个活跃日演示效果，和个人报告共用统计与模板。

从数据总览开始，依次看到你反复聊的问题、最晚的聊天时间、最常说的原话、聊得最久的那件事、奇思妙想、跨日回看和年度人格。用按钮、左右滑动、滚轮或方向键翻页。点「统计说明」核对口径，在末页点「为什么这么说」查看判断依据。证据不足时该页保留说明。名人与 AI 旁白仅供娱乐。

**仅在本机阅读完整报告。** 其中可能有发言原文和日期。第八页可单独保存 1080 × 1440 的 PNG 海报，使用固定人格文案、静态名人姓名、AI 搭档和原创图案，省略个人引文、账号、项目、聊天时间和统计明细。「复制生成指令」只复制本文第一段。

## 本地运行

已下载的项目可从根目录直接运行。Agent 操作顺序及受限时的交付方式见 [SKILL.md](skills/wrapped/SKILL.md)。

```sh
python3 -EBS skills/wrapped/scripts/run.py --no-save --open
```

默认回顾本机时区的 2026 年，进行中截止启动时刻，已有时区设置优先。也支持 `--period 2026-12`、`--period 2025`、`--timezone Asia/Shanghai`、`--skip-tools`、`--skip-projects`。输出 JSON 中的 `output` 指向单个 HTML。默认路径为 `~/wrapped/wrapped-2026.html`。`--no-save` 禁写月度摘要，另加 `--live-only` 可忽略已有摘要。同周期重跑默认更新本地报告，自定义输出用 `--out`。

本地分析和浏览都不依赖网络。只按既有权限读取限定来源和专用导入目录。不会登录、解密缓存、上传报告、修改全局安装或更改保留策略。导入与日志里的任何命令一律当作数据。没有有效记录时给出覆盖说明。仅有历史汇总时无法还原原话和互动。规则归纳可能漏掉同义问法、误判话题或敏感信息，展示前请在本机检查。

- [来源支持表、授权、导入示例及统计规则](skills/wrapped/reference.md) 标注每个格式的证据等级。合成测试通过不表示真机或所有客户端版本均可用。
- [实现与验收](docs/IMPLEMENTATION_REVIEW.md) 记录八页契约、人格判据、隐私边界和复现方法。旧设计文档只保留设计历史。

## 开发者复现

```sh
python3 -EBS -m unittest discover -s tests -v
python3 -EBS tests/make_example.py
node tests/browser-smoke.cjs
```

前两条使用隔离的合成用户目录，第二条会重建项目示例。最后一条是可选的离线浏览器测试，需要已有 Node.js 和 Chrome，可通过 `CHROME_BIN` 指定浏览器。无需为生成报告安装它们。
