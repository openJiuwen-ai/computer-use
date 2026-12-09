---
topics: ["window-observation", "build-runtime"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0807_cua-0451-d16-044-3d-launch-accessibility-lock"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D16-044-3d-launch-accessibility-lock"]
---

# [macOS] D16-044-3d-launch-accessibility-lock · Fiji 3D Viewer 从普通界面启动时，Java3D 渲染器持有 AWTTreeLock 并等待 AppKit，同时 Java 无障碍线程等待同一把锁。

任务 `D16-044`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · mechanism_reproduced

原台账责任判断 · Fiji's bundled Zulu Java 8 accessibility bridge and Java3D renderer

范围 · Fiji 3D Viewer 从普通界面启动时，Java3D 渲染器持有 AWTTreeLock 并等待 AppKit，同时 Java 无障碍线程等待同一把锁。停止工具侧跟读依旧复现，显式全局回车且无附带观察也复现。进程启动时走原生宏可打开体渲染。触发竞争的无障碍请求来源仍待确认。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D16-044-3d-launch-accessibility-lock`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] Fiji 从普通界面启动 3D Viewer 复现 Java3D 与 AWT 锁等待](I_20261208_0807_cua-0451-d16-044-3d-launch-accessibility-lock.md) · [同月目录](INDEX.md)
