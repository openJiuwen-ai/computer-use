---
topics: ["action-receipts"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#31"]
---

# 写入收尾失联抹掉已确定派发回执

200 项回放的历史复盘。按来源文件或批次日期登记。

系统设置自然观察超时退休会话，受控 finish 失联会丢已确定派发。

发现于 D01-001 起点准备，macOS 26.5.2 arm64 Worker01、SDK 0780473、驱动 dd35f254…d4da

0e1c03a 合入并经实机故障注入验证保留 dispatched 和 cleanup unknown。系统设置真实阻塞仍待查。

来源 `cua_issues:historical/replay-200-mechanisms.md#31`。

[同月目录](INDEX.md)
