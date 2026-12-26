---
topics: ["action-receipts", "window-observation"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#30"]
---

# OpenSCAD F6 后 AX 树阻塞与派发前查询失联回执

200 项回放的历史复盘。按来源文件或批次日期登记。

首次渲染真实完成，后续 AX 读取停滞；下一次无输入查询误报可能派发。

Worker02 运行 e1dae3b68563f4fe409ead1fa571b1123e3ae889，实际驱动哈希 a2f79a4f64b9794ed99aedab18e43f666caa3ce0ac9906bf2d18ab4e67acf6fe。OpenSCAD 2021.01 的任务实例是 PID 13041，另一个 PID 384 保持既有进程。本文以归档独立核对输入、原生故障和观察证据

23e1e60 经同签名驱动受控验证修复查询回执，F6 之后真实读树卡顿待查。

来源 `cua_issues:historical/replay-200-mechanisms.md#30`。

[同月目录](INDEX.md)
