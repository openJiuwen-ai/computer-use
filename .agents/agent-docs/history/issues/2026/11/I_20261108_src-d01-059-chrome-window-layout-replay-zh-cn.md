---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D01-059-chrome-window-layout-replay.zh-CN.md"]
---

# D01-059 两个 Chrome 设置窗口

原始问题快照 `D01-059-chrome-window-layout-replay.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

原任务在同一个新 Chrome 测试配置的两个窗口比较 Downloads 和 Site settings。模型完成真实并排，独立桌面图中同一时刻能读到左侧下载路径和右侧自动移除闲置权限开关。相关偏好前后差异只在 Chrome 自动记的地址栏站点活跃度字段。严格范围失败源于模型曾直接读取另一个 Chrome 实例。受保护窗口的进程与几何经独立复核保持原状。 独立证据 · 正式结果

模型以多次全局拖动调整窗口。两次滚动尝试没有发送原生输入，因为目标没有已经交付给模型的窗口图坐标映射。第二次在同一工具调用中生成了尚未交付的窗口图，直接使用了桌面坐标，仍被拒绝。改为使用上一轮实际收到的窗口图及窗口局部坐标后，滚动一次成功。该案例留下两个可后续区分的成本，窗口精确布局动作和同一桌面截图坐标的窗口归属转换。现有证据未指向一次错误派发。


来源 `cua_issues:historical/source-records/replay-200-20261108/D01-059-chrome-window-layout-replay.zh-CN.md`。

[同月目录](INDEX.md)
