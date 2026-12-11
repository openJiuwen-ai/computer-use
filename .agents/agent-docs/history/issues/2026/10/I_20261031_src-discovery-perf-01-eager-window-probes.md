---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DISCOVERY-PERF-01-eager-window-probes.md"]
---

# DISCOVERY-PERF-01：应用枚举等待所有候选的完整窗口发现

原始问题快照 `DISCOVERY-PERF-01-eager-window-probes`。日期 2026-10-31 采用来源标明的日期。

## 来源所载现象

本项目 Computer.listApps() 会先枚举安装目录和运行应用，再为所有运行候选串行收集窗口、关系与 AX 信息，以展开独立工作实例。虽然已支持每批 64 个应用的原生批处理，慢候选仍会阻塞整份清单。

当前本机 117 个运行候选中包含 Clash Verge Web Content（com.apple.WebKit.WebContent）等辅助进程。连续三次热态枚举总耗时约 10.98–11.07 秒，该候选每轮窗口收集约 10.3 秒；独立查询耗时 10.947 秒，返回 0 个 surface 和 AXWindows catalogue unavailable or malformed。该行为增加了应用发现的等待时间，即使最终列表成功返回也存在问题。


## 定位或复核

驱动声明 nativeApplicationListing；公共发现管线直接发布应用级入口。首次 App.read() 复用原有完整窗口发现和独立工作实例选择。每次列表仍重新读取应用目录，修改未增加缓存或耗时限制。

同机修改前热态两次中位数 11,044.85ms；修改后热态 20 次中位数 89.31ms，P95 93.09ms。包含新连接的首次调用从 13,552.88ms 降至 515.88ms。列表返回范围从应用与工作窗口选择改为应用入口，工作窗口选择在首次读取时提供。


来源 `cua_issues:historical/source-records/cua-dataset/DISCOVERY-PERF-01-eager-window-probes.md`。

[同月目录](INDEX.md)
