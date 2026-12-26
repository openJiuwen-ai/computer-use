---
topics: ["action-receipts"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#1"]
---

# 关闭末窗与进程退出的回执时序

200 项回放的历史复盘。按来源文件或批次日期登记。

关窗后旧应用窗口仍报告 observed，下一次目录才确认旧进程终结。

模型先只选中并移除本轮临时加的 TextEdit 登录项。精确列表的 AXRows 从 1 变为 0。它随后用公开 close_window(0) 请求关闭原设置窗口。请求 80 对原进程 PID 3301 的关闭按钮派发 AXPress。关闭前物理窗口为 CG 391。紧接的写后目录请求 83 仍返回旧进程的无标题窗口，后续图像和目录采集又报告 target process exited or changed。同一公开回执仍给出 window_lifecycle=observed 和旧窗口选择

区分已派发正常关闭、历史目录和同一进程终结的事实。

来源 `cua_issues:historical/replay-200-mechanisms.md#1`。

[同月目录](INDEX.md)
