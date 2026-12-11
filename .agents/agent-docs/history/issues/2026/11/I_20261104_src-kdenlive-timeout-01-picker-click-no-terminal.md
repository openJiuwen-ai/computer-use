---
topics: ["input-routing", "performance"]
sources: ["cua_issues:historical/source-records/cua-dataset/KDENLIVE-TIMEOUT-01-picker-click-no-terminal.md"]
---

# KDENLIVE-TIMEOUT-01：文件选择器点击没有返回终态

原始问题快照 `KDENLIVE-TIMEOUT-01-picker-click-no-terminal`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：未定；归因证据：部分确定。

原016其实点击Name区且没有terminal，possible不能定已派发；后出现Music权限提示不证明它造成超时。当前同Name点一次定向首效、无新补丁。


## 定位或复核

状态：旧 9453 超时仍待归因；2026-11-03 当前原 Name 坐标点击首次生效已验收，无新增 SDK 补丁，priority=null。

D12-027的016先在文件选择器范围点击(390,391)，13315ms后超时，750ms清理宽限内未收到terminal；公开effect为possible。随后计划的路径输入、Return与read没有完成。017的新Desktop观察出现Apple Music访问请求，018正常拒绝后继续任务。


来源 `cua_issues:historical/source-records/cua-dataset/KDENLIVE-TIMEOUT-01-picker-click-no-terminal.md`。

[同月目录](INDEX.md)
