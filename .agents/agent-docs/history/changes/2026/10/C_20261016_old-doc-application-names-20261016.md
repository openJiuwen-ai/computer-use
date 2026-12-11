---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/application-names-20261016.zh-CN.md", "document-revision:48314d075ec090213aeba18768e14df841876ec2"]
---

# 本地化应用名称的选择与身份验收

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

2026-10-16，macOS 26.6.1（25G76）、Apple Silicon。源码基线 751859e9。本项改善应用选择，不修改元素输入、前台策略、截图或无障碍压缩。

TextEdit 完整任务的两轮轨迹均出现 computer.app("TextEdit").read() 无唯一匹配，模型改用“文本编辑”或目录 ID 才继续。基线正式 MCP 再次复现：listApps 明确包含运行中的“文本编辑”，英文名称仍返回 element_not_found，且没有派发动作。

## 机制与选择

v5-native-launch.py --alternate-names 创建声明基本名和中文显示名不同的普通 AppKit 应用，在首次 read 前检查目录选择；随后验证实际启动、窗口内容、截图、两种名称复用同一实例，以及原生 launch 仅一次。以 --deferred-window 叠加首次观察失败及后续同句柄恢复，不能通过重新启动掩盖窗口尚未创建。

修改前 · .artifacts/v5-native-launch-20261016T070037-780292/：名称匹配失败，尚未启动；对应 application-names-before.log。

## 验证及边界

Swift 的 ApplicationCatalog.Entry 保存当前显示名外的基本／本地化 CFBundleDisplayName、CFBundleName 及 .app 包文件名，去掉空白与重复值。没有业务应用名称表或语言翻译规则。

内部 application 事实增加可选 aliases，最多 16 个非空白字符串；目录与启动回执共用校验。旧驱动省略字段时行为保持，使用新字段须同时更新 Python。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/application-names-20261016.zh-CN.md`。 版本 `48314d075ec090213aeba18768e14df841876ec2`。 内容摘要 `96073f03e201078d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/48314d075ec090213aeba18768e14df841876ec2/docs/archive/acceptance/2026-10/read/application-names-20261016.zh-CN.md)

[同月目录](INDEX.md)
