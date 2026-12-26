---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/README-v2.zh-CN.md"]
---

# D01-058 · LaunchServices 对照夹具 V2

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

V1 的两轮分别锁定了公开开关 233、416，且各自能按观察 ID 对应原生 AX 开关。开关、提供方、签名驱动及窗口几何通过核对。两轮均未进入测量操作，自有 Chrome 均已退出，原有 Chrome 窗口保持一致。首轮报告

原轮的 AXScrollArea 为 (22,139,1200,690)。V1 两轮为 (22,195,1200,634)。截图和 AX 都显示 V1 有一条 Chrome 配置加密重启提示，刚好占据 56 点。两者底边仍是 y=829，开关仍是 (988,828,27,1)。完整视口不同，原脚本的几何断言因此无法通过。V1 只写出 TaskGroup 的外层异常，无法从报告确定该断言是否为最先失败的检查。V1 开关轮截图 · 原任务归档

原件涉及 在 Worker01 复跑。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/README-v2.zh-CN.md`。 内容摘要 `78e2ad845501b340`。

[同月目录](INDEX.md)
