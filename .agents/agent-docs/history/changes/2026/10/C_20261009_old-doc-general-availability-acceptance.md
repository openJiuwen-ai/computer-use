---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/general-availability-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 跨应用发布验收（2026-09-27–28）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

结论：32 个应用完成观察验收，31 个应用取得真实任务的功能效果证据；累计 90 次 ReAct 运行、1,972 次工具调用，已通过当前 macOS／Apple Silicon 交付范围的发布验收。 统计包含失败、恢复、中间实现及定向回归，不代表首次成功率。除办公、浏览器、编辑器、图像和系统应用外，新增脚本编辑器的编辑保存、磁盘工具的只读信息查看、Grapher 的直接 PDF 导出；最后一项首次任务超时，修复后分段复测通过。已补 macOS 26 独立虚拟机与 macOS 14.8.3 Sonoma 的真实任务。任务完成、纯 UI 合规和桌面恢复分别判定，不能混为一个成功率。

## 机制与选择

行键盘接收者：按原生包含／选择关系，将行上的键盘意图交给所属集合的实际 responder，隔离其他选中行。

计算器示例经验包：显示名称与新增动作／标签元数据分开解析；保留歧义拒绝。旧的用户安装包不会被擅自覆盖。

## 验证及边界

默认启动模式修复补齐 README 用法与运行行为的不一致：省略 mcp 时原先写死 shared，忽略主机显式 exclusive；现在读取并验证模式，启动提示同步，显式远程命令仍保持优先。通过真实 MCP 子进程复现旧错误，修复后 101 项 Agent 测试通过。

独立虚拟机以默认本机配置、exclusive、空经验库完成计算器及 TextEdit 编辑保存，22 次调用、零工具错误。全部轨迹、最终截图、文件逐字检查通过，无关文件保持不变。1,242 次桌面采样完整覆盖、最大间隔 197 ms；前台和鼠标变化属于独占模式，不冒充后台恢复。累计为 83 次 ReAct 运行、1,852 次调用，应用覆盖仍为 32／31。Sonoma 镜像正在准备，尚不计为旧系统运行证据。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/general-availability-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `b6eb659a8f2aff11`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/general-availability-acceptance.zh-CN.md)

[同月目录](INDEX.md)
