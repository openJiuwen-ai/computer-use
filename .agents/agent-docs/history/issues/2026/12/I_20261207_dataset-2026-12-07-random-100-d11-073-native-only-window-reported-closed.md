---
topics: ["foreground", "window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0314_cua-0426-d11-073-native-only-window-reported-closed"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-073-native-only-window-reported-closed"]
---

# [macOS] D11-073-native-only-window-reported-closed · GIMP 的独立 Python 控制台在 WindowServer 中仍然存在并可截图，AX 窗口和焦点查询无法完成。旧版把缺少 AX 根窗口误报为关闭。

任务 `D11-073`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · recovery_verified

原台账责任判断 · macOS input scope liveness inferred from AX window membership

范围 · GIMP 的独立 Python 控制台在 WindowServer 中仍然存在并可截图，AX 窗口和焦点查询无法完成。旧版把缺少 AX 根窗口误报为关闭。候选版显示实际路线约束及兜底用法，仍保留已关闭窗口的拒绝。同一会话中的显式 Computer.click 一次聚焦原控制台，随后 Computer.paste 的字符在原窗口读回。该控制台的后台定向键盘路线仍待验证。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-073-native-only-window-reported-closed`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] GIMP 的独立控制台仍存活却被 SDK 报为关闭](I_20261208_0314_cua-0426-d11-073-native-only-window-reported-closed.md) · [同月目录](INDEX.md)
