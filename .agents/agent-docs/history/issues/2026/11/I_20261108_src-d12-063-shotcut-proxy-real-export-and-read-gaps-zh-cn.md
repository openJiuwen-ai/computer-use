---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D12-063-shotcut-proxy-real-export-and-read-gaps.zh-CN.md"]
---

# D12-063 · Shotcut 代理实测、实际渲染来源与读写缺口

原始问题快照 `D12-063-shotcut-proxy-real-export-and-read-gaps.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

冻结素材是 1,266,142 字节、12 秒、640×360 的 video.mp4。执行前同窗独立检查只有 V1 单片，适合窗口、代理关闭、代理目录和输出目录为空。首次准备实例使用默认应用配置，打开素材后退出。实际任务用同一版本的专用 --appdata 进程 PID 51166、CG 3653，旧 PID 404、CG 122 保留。公开提示只补了准确拥有路径及双实例边界。初态


## 定位或复核

准备时 Go to 已选中准确的 video.mp4。整窗树读取三次都遗漏选中文件行，只有目录名和 Open。首次独立截图显示蓝色选中、准确文件名、预览和可用 Open，同一 SDK 的准确 Open 点击成功。与 Zotero 的深层列覆盖缺口表象一致。Shotcut 原生采集是否有相同的前序列耗尽，仍需把这组原始日志与 Zotero 做逐请求对齐。选中截图 · 随后 Open

同一个 Open File 原生窗口的首次独立截图被标记历史，且无法构造坐标。原因需与 Wireshark 已确定的部分目录耦合做同一时刻比对。模型后段的另一条路径不同。模型在同一次 MCP 执行里刚请求新图，就试图基于它构造点位，图在工具返回前还未交付。当轮没有派发全局鼠标。不要把这个同调用时序与已经交付图像的坐标缺口混为一项。


来源 `cua_issues:historical/source-records/replay-200-20261108/D12-063-shotcut-proxy-real-export-and-read-gaps.zh-CN.md`。

[同月目录](INDEX.md)
