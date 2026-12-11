---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-OBS-01-desktop-capture-input-readiness.md"]
---

# VMSETUP-OBS-01：虚拟机桌面观察不可用于输入时的 Computer 级键盘准备

原始问题快照 `VMSETUP-OBS-01-desktop-capture-input-readiness`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

桌面capture observation-only时Computer键被拒，App HID键可用、后有稳定图；三次ParaView准备只有after相同，无before census，不能说明VM全局键盘不可用。


## 定位或复核

状态：待归因、待复验；尚未证明是项目缺陷，也未证明虚拟机全局键盘不可用。

准备期间数次桌面截图报告窗口目录在捕获时变化，标为 observation-only。随后 Computer.pressKey('7') 被拒，明确未派发；仅 Computer.read(view='tree') 后再调用报告 desktop observation missing or expired。应用范围的坐标点击与键盘输入则分别使计算器显示 0、7，窗口坐标点击回执证实使用 macos.hid.v1。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-OBS-01-desktop-capture-input-readiness.md`。

[同月目录](INDEX.md)
