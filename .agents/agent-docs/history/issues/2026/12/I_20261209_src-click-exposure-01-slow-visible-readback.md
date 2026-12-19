---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-CLICK-EXPOSURE-01-slow-visible-readback.md"]
---

# [macOS] MACOS-CLICK-EXPOSURE-01 — 滚动后已可见的目标因慢采样被误报无进展

原始问题快照 `MACOS-CLICK-EXPOSURE-01-slow-visible-readback`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：独立一般机制已修复并通过原公开操作实机首效；作者提交 9b3dbcf9df6a61f4320077357043e05d9cf8124e，root 已合入 6728bd23。priority：null，由 root 维护。本卡来自 MEDIA-WRITE-03 调查，不追认其历史 trace 中没有记录的逐采样时序。

所属阶段为 ScrollNativeClickTargetPass 的滚动准备读回。原等待先固定最长 0.4s 的局部期限；AX 查询返回新 frame 后把 changedAt 设为查询完成时间，仍要求至少 60ms 稳定。若这次查询已耗尽局部期限，即使新采样已无 exposure 且有可见交集，也直接报 “the original element's scroll region did not move toward the target”，请求 click 尚未发送。


## 定位或复核

历史 MEDIA-WRITE-03 已有“横条 0→1、文件显示、点击未发送”的证据，但没有读回采样耗时，故此机制不能冒充原 trace 的已证根因。当前 Shotcut 既有后台 Open File 的独立文件元素点击只发了一次 wheel，随后水平条仍 0、文件未显示；它未进入新完成条件，首效失败单列，不作为本修复通过项，也未证回归。一次后台 CmdShiftG 亦未见效果，未追查其他输入机制。

实际已签名 App：[本机路径]，二进制在 Contents/MacOS/computer-use-driver，SHA256 为上表候选值。root 可直接安装该 App，不需重新构建。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-CLICK-EXPOSURE-01-slow-visible-readback.md`。

[同月目录](INDEX.md)
