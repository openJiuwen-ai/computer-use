---
topics: ["input-routing", "preview"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#45"]
---

# Preview 缩略图拖拽事件链未完成实际重排

200 项回放的历史复盘。按来源文件或批次日期登记。

拖拽已进入公开定向机制，实际缩略图未按要求重排。

在 Worker02 以 0e1c03a 重放 D03-052。源 PDF 的独立初始页序为 P1、P2、P3、P4。两次有效的应用定向拖拽向自有 Preview PID 10228、WindowServer 窗口 1465 完整投递了按下、61 个拖动事件和抬起，收尾成功。原生操作回执确认派发。第一次只改变当前页，两次均未重排。另一次元素到坐标的无效参数调用在派发前失败，单独统计

原应用同初态对照和隔离 AppKit 系统拖放分别留档。

来源 `cua_issues:historical/replay-200-mechanisms.md#45`。

[同月目录](INDEX.md)
