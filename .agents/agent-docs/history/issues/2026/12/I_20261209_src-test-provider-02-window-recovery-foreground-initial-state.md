---
topics: ["foreground", "verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/TEST-PROVIDER-02-window-recovery-foreground-initial-state.md"]
---

# TEST-PROVIDER-02：窗口恢复工装没有达到真实前台初态

原始问题快照 `TEST-PROVIDER-02-window-recovery-foreground-initial-state`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：初态限制／恢复分支待验证（测试工装）。

受控Window01虽然固定options请求foregroundAtLaunch=true，实际SDK图像与独立oracle均为Code9604前台、工装active/key/main=false。唯一Element replace在真实full证明后，工装makeFirstResponder(nil)把接收者从NSTextView改为NSWindow；系统三种focus均指原窗口，但foreground=false不符合生产恢复资格。后端保留守卫，正文0，原值20及两个保护字段不变。公开partial来自已执行的准备／选区，不改记none。


来源 `cua_issues:historical/source-records/cua-dataset/TEST-PROVIDER-02-window-recovery-foreground-initial-state.md`。

[同月目录](INDEX.md)
