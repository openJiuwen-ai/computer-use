---
topics: ["build-runtime"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0330_cua-0427-mlt-startup", "I_20261208_0336_cua-0429-timeline-insertion"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D12-026-kdenlive-runtime-crashes-before-task"]
---

# [macOS] D12-026-kdenlive-runtime-crashes-before-task · Kdenlive 24.12.3 在 MLT 启动时因重复注册 opencv-caffe.proto 退出。24.08.3 能打开并设置 640×360、25 fps。

任务 `D12-026`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · blocked_precondition

原台账责任判断 · Kdenlive package startup and timeline preparation on the test Mac

范围 · Kdenlive 24.12.3 在 MLT 启动时因重复注册 opencv-caffe.proto 退出。24.08.3 能打开并设置 640×360、25 fps。拖入素材和用键盘插入分别导致应用 SIGSEGV，故障栈分别落在画面呈现和对象释放。用例的时间线初态尚未建立。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D12-026-kdenlive-runtime-crashes-before-task`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] Kdenlive 24.12.3 初始化 MLT 时重复注册 OpenCV 描述符](I_20261208_0330_cua-0427-mlt-startup.md) · [相关 · \[macOS\] Kdenlive 24.08.3 插入素材时应用崩溃](I_20261208_0336_cua-0429-timeline-insertion.md) · [同月目录](INDEX.md)
