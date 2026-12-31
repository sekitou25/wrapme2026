# Wrapped 本地增强版

从允许的本地会话和用户导出生成一份可以断网翻阅的中文月报或年报。无需对话问答、账号、远端服务或第三方 Python 包。项目内技能入口为 [SKILL.md](skills/wrapped/SKILL.md)，使用 Python 3.9+。

**先看效果**　直接打开 [合成示例报告](examples/wrapped-demo.html)。按左右键或滑动翻页，可查看计划、分享单卡。示例中的 6 条输入、4 个会话均来自合成数据。

## 在项目根目录运行

```sh
python3 skills/wrapped/scripts/run.py --settings
python3 skills/wrapped/scripts/run.py --period 2026-12 --timezone Asia/Shanghai
```

第一条仅显示生效设置。第二条读取允许的记录并生成报告，返回的 `output` 为本地文件路径。省略周期时使用自动选期。默认目录为 `~/wrapped/`。`--no-save --live-only` 可同时关闭历史写入和回放。没有证据时省略目标或卡片，空数据也会生成覆盖说明。程序不改保留策略或定时任务。

开始使用前可查看 [工具支持表、导入样例和范围配置](skills/wrapped/reference.md)。无配置时读取限定路径中的会话候选和专用导入目录。只想用导入时按说明设置来源白名单。新增客户端与厂商导出只验证了列出的合成结构，未核验真实产品版本。不要向外分享含私密卡片的完整 HTML。

## 用合成数据复现

```sh
python3 -BS -m unittest discover -s tests -v
python3 -BS tests/make_example.py
```

第二条只重建示例。测试在项目内创建临时 HOME、XDG 和临时根，结束后清理。另可用已安装的 Node 和 Chrome 执行 `node tests/browser-smoke.cjs` 检查离线导航。非默认安装路径可用 `CHROME_BIN` 指定。

[复核意见、实现取舍与实测结果](docs/IMPLEMENTATION_REVIEW.md) 记录了全部 11 项处理和仍需真实样本验证的边界。
