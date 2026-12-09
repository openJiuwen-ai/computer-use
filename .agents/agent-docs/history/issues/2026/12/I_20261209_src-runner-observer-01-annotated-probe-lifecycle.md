---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-OBSERVER-01-annotated-probe-lifecycle.md"]
---

# RUNNER-OBSERVER-01：只读监听实验的生命周期与异步调用缺陷

原始问题快照 `RUNNER-OBSERVER-01-annotated-probe-lifecycle`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

归属：验证工具问题。状态：离线修复与独立审查通过，尚未部署实机。

Kdenlive 点击消费取证的准备包在部署前发现四处缺陷：一次回调突发可能突破事件数量上限；启动元数据保存失败可能遗留自有监听进程；异步 App.element() 缺少 await，旧同步 fake 未暴露该错误；启动时的 CancelledError 被宽泛异常处理改成不可用结果，元数据报错还可能替换原取消。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-OBSERVER-01-annotated-probe-lifecycle.md`。

[同月目录](INDEX.md)
