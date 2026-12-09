---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/v02-acceptance.zh-CN.md", "document-revision:adf5364df62ec2d4ed4a867c2c605334ca348296"]
---

# v0.2 接口与真实桌面验收

研发或验收记录。日期 2026-09-15 采用来源标明的日期。

日期：2026-09-15。TypeScript、macOS 驱动、MCP 和 Skill 已同步为 v0.2。保留 Computer → App → Element、AppState 的 text/screenshot 两个字段和一个 MCP 工具；公共方法只新增 Element.focus，共10个方法、8种后端命令。

本轮实际调用本项目的 computer_use MCP，在 macOS 虚拟机中执行。没有使用 Codex/Sky 替代本项目后端。测试包括 Observation Probe、LibreOffice、Pointer Probe，以及共享桌面的 Desktop Probe。逐次代码、工具响应、PNG 和内部日志保存在本地 .artifacts/v02-acceptance。这批产物不纳入 Git；可复用夹具和验收代码在 src/tests 下。

## 验证及边界

空值、未知值、字段边界 · Value: ""、Value: 、Value: " " 分别表示已知空、未知、真实文字。逗号、引号、Tab、首尾空白正确转义。见 01。

多行与长正文 · 8,000字符预算以独立 Omitted: 2943 characters (Value) 表示截断；正文中伪节点、伪焦点摘要、原有 Omitted 文字仍留在 · 续行中。

原件涉及 验收结果、46格任务、根据实测追加的修正、复验与范围。

原件 `cua-programmatic-toolkit:docs/v02-acceptance.zh-CN.md`。 版本 `adf5364df62ec2d4ed4a867c2c605334ca348296`。 内容摘要 `24e3de22d879b030`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/adf5364df62ec2d4ed4a867c2c605334ca348296/docs/v02-acceptance.zh-CN.md)

[同月目录](INDEX.md)
