---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/KDENLIVE-DIVIDER-DRAG-01-partial-and-undock.md"]
---

# KDENLIVE-DIVIDER-DRAG-01：分隔条拖动部分派发并出现面板脱离

原始问题快照 `KDENLIVE-DIVIDER-DRAG-01-partial-and-undock`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

原实际down等于capture推导点，图中点位于Timeline标题上缘，undock与标题拖动一致，主要支持模型把标题当分隔条；已知partial正确配对up。


## 定位或复核

原日志已确认 move/down/2×drag 后 content readiness 拒绝，最后已发送点正常配对 release，partial／cleanup complete；未发现缺 up 或内部重放。旧 PNG 的 (480,406) 有落在 Timeline 标题区域的可能性，不能借后续机制修复认定它原本就是合法 separator。

worker01 当前正确 separator (600,521)→(600,420) 在旧驱动一次生效且保持停靠。由同组检查独立证实并修复的“已按住拖拽仍依赖键盘 key window”记录为 MACOS-DRAG-FOCUS-01，有 AppKit 最小复现、旧版失败、同初态桌面正控及候选原 app.drag 首效证据。本历史卡仍待归因，不因新机制验收关闭；候选 worker02 的后台 separator 调用完整派发但首效未确认，亦单列，不计通过。


来源 `cua_issues:historical/source-records/cua-dataset/KDENLIVE-DIVIDER-DRAG-01-partial-and-undock.md`。

[同月目录](INDEX.md)
