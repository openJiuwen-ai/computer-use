---
topics: ["input-routing", "foreground", "agent-integration"]
relations:
  related: ["I_20261106_cua-0342-desktop-point-native-transform"]
sources: ["cua-docs:deepagent-20261106-global-click-coordinate-review.zh-CN.md"]
---

# 2026-11-06 DeepAgent 全局点击后腾讯会议退到后台

研发或验收记录。日期 2026-11-06 采用来源标明的日期。

最新运行 20261106T014621Z-ba500402 中，模型把交付桌面截图的像素坐标直接传给了 computer.click(at=(x, y))。macOS 当前合同将该裸元组作为系统屏幕坐标直接派发，两者在这次双屏、缩放截图中不同。点击实际落在 ChatGPT 窗口上，系统将其带到前台，腾讯会议因此退到后台。

原生记录中前台切换发生在 mouseDown 之后、mouseUp 之前；全局路线只有 move/down/up，没有激活其他应用或归还前台的效果。foregroundRestoration=notUsed。后续读取开始时前台已经变了，不能归因为写后读取或清理恢复。

## 验证及边界

运行源码为主仓 7ac41c0db2dcd73c64f13c079407e00124051dd5，实际 SDK 路径为 [本机路径]。

原生驱动 SHA-256 为 dbab5a483f191ec06dccd07cdc542d61d6137c4b854176bb11e0d827118752ad，路径为主仓 .build/ComputerUseDriver.app/Contents/MacOS/computer-use-driver。这是已经合并输入基础与 App 窗口范围的版本，不能归为使用旧工作树或旧驱动。

原件涉及 实际版本与证据、时间线（北京时间）、坐标为何不同、错误假设与实际生效位置、具体整改范围、同轮其他发现。

原件 `cua-docs:deepagent-20261106-global-click-coordinate-review.zh-CN.md`。 内容摘要 `59e24a1013622355`。

[相关 · \[macOS\] 全局点击错用交付坐标，腾讯会议退到后台](../../../issues/2026/11/I_20261106_cua-0342-desktop-point-native-transform.md) · [同月目录](INDEX.md)
