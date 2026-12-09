---
topics: ["foreground", "window-observation", "verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/SHOTCUT-MODEL-01-post-activation-desktop-check-missing.md"]
---

# SHOTCUT-MODEL-01：激活后未重新观察真实Desktop，合理恢复路线未验证

原始问题快照 `SHOTCUT-MODEL-01-post-activation-desktop-check-missing`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：模型与执行流程；归因证据：已确认。

实际激活发生在旧Desktop读取之后，演员随后只读离屏App就结束，未做新的Desktop观察；已证合理恢复覆盖不足，且默认图片状态丢失另属已修观察卡。


## 定位或复核

状态：待归因（模型/执行流程恢复覆盖缺口），未完成复核。priority: null。不改变任务grade，也不据此认定全部未完成由模型造成。

112/009的Computer.read是在Shotcut实际激活之前，看到Kdenlive；010随后已实际激活Shotcut但请求click零派发，011只读App离屏窗口图，之后即reset/close，没有新的Computer.read或Desktop输入。两张App图的明确onScreen/ownerForeground样本还在默认展示中丢失，关联SHOTCUT-OBSERVE-01，故模型所知与raw后台事实必须分开判断。


来源 `cua_issues:historical/source-records/cua-dataset/SHOTCUT-MODEL-01-post-activation-desktop-check-missing.md`。

[同月目录](INDEX.md)
