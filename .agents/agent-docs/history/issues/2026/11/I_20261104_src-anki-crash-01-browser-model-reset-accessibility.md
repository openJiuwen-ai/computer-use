---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/ANKI-CRASH-01-browser-model-reset-accessibility.md"]
---

# ANKI-CRASH-01 — Anki Browser设置到期后的崩溃

原始问题快照 `ANKI-CRASH-01-browser-model-reset-accessibility`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：应用或系统；归因证据：已确认。

Apple IPS把异常终止定位在Anki进程的Qt Cocoa无障碍对象销毁链，紧接Browser树模型reset/setModel；是应用/框架崩溃，不是SDK异常被误报为应用退出。


## 定位或复核

状态：待归因；Apple报告证实应用崩溃，尚未证明SDK输入/采集是直接原因。

D09-013/development88/68e，原036设置到期输入0、原1438 OK派发后read失败；同请求UTC00:48:08.359–09.359，Apple capture00:48:09.409，Anki22908（00:32:05启动）SIGABRT。lastExceptionBacktrace有NSCFString hasSuffix、libqcocoa偏移548456/549972/540752、QAccessibleCache::deleteInterface、QAccessible::updateAccessibility、QAbstractI…


来源 `cua_issues:historical/source-records/cua-dataset/ANKI-CRASH-01-browser-model-reset-accessibility.md`。

[同月目录](INDEX.md)
