---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#18"]
---

# Shotcut 代理实际渲染来源及读写缺口

200 项回放的历史复盘。按来源文件或批次日期登记。

需要独立验证实际输出渲染来源、保存和读写行为。

冻结素材是 1,266,142 字节、12 秒、640×360 的 video.mp4。执行前同窗独立检查只有 V1 单片，适合窗口、代理关闭、代理目录和输出目录为空。首次准备实例使用默认应用配置，打开素材后退出。实际任务用同一版本的专用 --appdata 进程 PID 51166、CG 3653，旧 PID 404、CG 122 保留。公开提示只补了准确拥有路径及双实例边界

查看冻结判据与实测缺口，分别复验。

来源 `cua_issues:historical/replay-200-mechanisms.md#18`。

[同月目录](INDEX.md)
