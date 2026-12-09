---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D01-008-close-process-exit-receipt.zh-CN.md"]
---

# D01-008 正常关闭伴随进程退出时，窗口状态仍报告 observed

原始问题快照 `D01-008-close-process-exit-receipt.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

模型先只选中并移除本轮临时加的 TextEdit 登录项。精确列表的 AXRows 从 1 变为 0。它随后用公开 close_window(0) 请求关闭原设置窗口。请求 80 对原进程 PID 3301 的关闭按钮派发 AXPress。关闭前物理窗口为 CG 391。紧接的写后目录请求 83 仍返回旧进程的无标题窗口，后续图像和目录采集又报告 target process exited or changed。同一公开回执仍给出 window_lifecycle=observed 和旧窗口选择。原生与模型证据

下一次明确的应用目录请求 94 退休旧应用实例并只报告已安装、未运行。请求 103 经 NSWorkspace 启动后，实际出现新的 Settings PID 34638 和 CG 2771。模型进入登录项，原生 AXRows 与独立截图均证实列表为空。本轮任务两个判据和范围都通过，临时项已清理，原辅助功能显示页恢复。正式评分 · 独立截图


来源 `cua_issues:historical/source-records/replay-200-20261108/D01-008-close-process-exit-receipt.zh-CN.md`。

[同月目录](INDEX.md)
