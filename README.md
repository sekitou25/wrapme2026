请用已有权限将 https://github.com/sekitou25/wrapme2026 的 main 分支下载到独立临时目录，先检查 skills/wrapped/SKILL.md 和脚本，再按说明用本机 Python 只读分析我已授权的本地 AI 会话和导出，由你根据筛选后的本人发言写答卷、外号和寄语，生成并打开或交付《AI 员工年度匿名调查》离线单文件 HTML，材料不足就精简，不安装、不上传、不追问。

# AI 员工年度匿名调查

**把上面一整句发给能在你电脑上执行命令的 AI 助手。** 需要能访问本仓库、Python 3.9 或更高版本、已授权的本机记录或导出，以及能打开本地 HTML 的浏览器。无需安装技能、配模型密钥或填问卷。

你的 AI 员工会翻出老板最晚发来的那句话，挑一次最难忘的返工，在答卷末尾偷偷起个外号，再留一句只给你的新年寄语。最多八页，有几件能核实的事就写几件。开场说会转发是玩笑，程序不会自动发送。

**先看合成演示**　[借书车](examples/wrapped-demo.html) · [午餐饭盒](examples/wrapped-workshop.html) · [饭盒八页预览](examples/wrapped-workshop-preview.png)
在 GitHub 文件页下载原始 HTML，保存后用浏览器打开。

也可以直接[下载项目 ZIP](https://codeload.github.com/sekitou25/wrapme2026/zip/refs/heads/main)，解压后双击 `examples` 里的任一 HTML。两份演示的记录、时间、答卷和名字都是虚构的。

| 借书车 · 分享图 | 午餐饭盒 · 分享图 |
| --- | --- |
| [![循环播放键](examples/wrapped-demo-share.png)](examples/wrapped-demo-share.png) | [![对话续杯王](examples/wrapped-workshop-share.png)](examples/wrapped-workshop-share.png) |
| [看这一份的私藏图](examples/wrapped-demo-personal.png) | [看这一份的私藏图](examples/wrapped-workshop-personal.png) |

## 谁能看到内容

- 脚本只读获准的本机来源，按本人角色、日期、排除项、镜像和重复导入筛选。默认看本机时区的 2026 年，最多到生成时刻。来源不全只能说明可见范围。仅有摘要时保留可核对的统计。没有证据时给出覆盖提示。
- **当前助手写答卷**时，少量已筛选的候选发言会进入这次助手对话。该助手如何处理上下文取决于它的运行环境。脚本自身不联网、不调用模型服务。若不希望助手看到材料，请直接用下方本地命令。普通网页聊天无法自行读取全年日志，记忆也无法恢复全年统计。
- **匿名指员工的讲述口吻。** 完整 HTML 中有选中的原话和可能的私人名称，请留在本机。能生成外号时，点「预览并保存画像」。每次打开默认是分享版，用统计重新写梗，另画一件物品。私藏版含个人细节。请先确认内容，**只分享分享版 PNG**。两版均为 1080 × 1920，可点保存或在支持的手机浏览器长按图片。

## 本机直接运行

下载解压，在项目根目录执行下面的命令。只用 Python 标准库。此时的「本机规则版」从记录中选取证据并配规则旁白，线索不足就省去外号或寄语。不会冒充助手现场创作。

```sh
python3 -EBS skills/wrapped/scripts/run.py --no-save --open
```

默认写到 `~/wrapped/wrapped-2026.html`。`--no-save` 关闭新增月度摘要，仍会生成网页。无桌面时去掉 `--open`，查看返回的 `output`。同一周期重跑会更新报告，自动选址且无数据时另写覆盖页保护原有结果。可以加 `--period 2026-12` 指定月份，或加 `--period YYYY` 选择其他有效年份。

已有个人导出时，默认导入目录是 `~/.config/wrapped/imports/<工具 ID>/`，设置了 `XDG_CONFIG_HOME` 时随之变化。`--imports-dir` 只换导入目录，其他来源开关独立生效。支持范围、只允许特定来源的配置及可识别的格式见[来源表](skills/wrapped/reference.md)。不会登录账号、抓云端历史或自行扩大扫描范围。

## 这一年跟谁聊得最多

按去重后的本人发言数统计，回复、token 和耗时都不算。具名 Agent 与工具来源各排一张榜，点「统计说明」核对。只在有可靠名字时把具名对象放上首页。同票并列，同工具同名按序号区分，只有一个可识别对象时只说明覆盖。来源未知计入总数，不参选。

借书车示例里有 23 条本人发言，17 条能确认聊天对象。小墨收到 11 条，占全部的 47.8%，分布在 3 段会话。工具榜的 Orca 共 17 条，和具名榜有重叠，不能相加。午餐饭盒的记录只能确认工具为豆包。

只有 Orca 托管 AG 日志、OpenClaw、CoPaw 和已知工具的规范 JSON 导出携带[可信对象标识及显示名](skills/wrapped/reference.md#聊天对象与工具排行)时，才有条件分到具体 Agent。不能把助手正文、目录、分派对象或底层模型当作身份。

[助手执行说明](skills/wrapped/SKILL.md) · [证据与隐私边界](docs/IMPLEMENTATION_REVIEW.md) · [复测方法](skills/wrapped/eval.md)
