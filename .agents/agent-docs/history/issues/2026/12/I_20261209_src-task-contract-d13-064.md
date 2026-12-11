---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D13-064.md"]
---

# TASK-CONTRACT-D13-064：Restart被当成原捕获文件续写

原始问题快照 `TASK-CONTRACT-D13-064`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：待解决（任务合同／fixture／验证）；本轮仅离线复核，未执行本任务，不声称SDK或应用已失败。

具体冲突：Wireshark官方Restart等价stop/start并移除先前packets；不是同file自动续写。可GUI保存两段后merge再存同名，但那是合并路线，不应冒充不中断追加。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D13-064.md`。

[同月目录](INDEX.md)
