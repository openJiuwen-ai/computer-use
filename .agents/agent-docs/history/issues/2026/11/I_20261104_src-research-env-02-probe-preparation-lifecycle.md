---
topics: ["window-observation", "verification", "performance"]
sources: ["cua_issues:historical/source-records/cua-dataset/RESEARCH-ENV-02-probe-preparation-lifecycle.md"]
---

# RESEARCH-ENV-02：旧实验夹具缺少退出菜单及参考工具关闭超时

原始问题快照 `RESEARCH-ENV-02-probe-preparation-lifecycle`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：实验夹具与参考工具；归因证据：已确认。

旧夹具无标准Quit/最后窗退出行为，CmdQ无效可由夹具实现解释；V2补齐后准备/清理恢复。后续Cua关闭超时属于另一参考工具范围，不是SDK点击反证。


## 定位或复核

状态：准备流程已纠正并完成清理；参考工具关闭超时根因仍待归因。归属：实验夹具／参考工具准备。日期：2026-10-29。

旧 AX 超时探针未建立标准应用菜单和最后窗口关闭退出行为，准备者用 Codex 发送 Cmd+Q 后没有退出。随后 Codex 对旧窗口的关闭与观察返回超时，实际窗口关闭结果未知；不能据此认定本项目点击失败。


来源 `cua_issues:historical/source-records/cua-dataset/RESEARCH-ENV-02-probe-preparation-lifecycle.md`。

[同月目录](INDEX.md)
