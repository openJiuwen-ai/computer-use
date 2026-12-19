---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D12-015-reaper-shifted-key-shortcuts.zh-CN.md"]
---

# D12-015 · SDK 无法按出菜单显示的 +

原始问题快照 `D12-015-reaper-shifted-key-shortcuts.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

REAPER 的 View → Zoom 有启用的 Zoom in，公开菜单树显示 Shortcut: "+"。独立读取为元素 64，模型后来取得的是 261。相邻的 Zoom to selected media items 是另一项命令，显示 _。见独立菜单观测与模型观测。

模型工具调用 7 的第一条 app.press_key('+', window=0) 在 1.35 ms 内报 unsupported key or modifiers 和 Effect: none，因此后续坐标操作也未执行。调用 8、9 发出了 unshifted =，该回执只确认键盘派发。原运行没有 shift+= 对照。模型后续的 app.press_key('?') 同样被本地语法拒绝。见实际调用 7、实际回执及问号回执。


## 定位或复核

先在同版本 REAPER 的可丢弃副本确认当前键盘布局、精确窗口、Arrange 接收者、时间标尺的左右时间和光标位置。分别从相同初态执行 app.press_key('shift+=', window=ref)、无 Shift 的 =，以及独立执行上述 Zoom in 菜单叶子。用标尺时间跨度验证缩放，用原生日志或独立输入见证确认接收者和键事件。若定向 shift+= 已派发却不缩放，分离人工物理按键的结果与 SDK 定向派发，先归因再扩语法。

物理 shift+= 确认等价于此处 + 后，给 macOS 增加一个有限的显示标点入口，保留原有物理键语法。公共解析需支持裸 +、?，明确约定带修饰的 + 拼写和 ++、空段等非法输入。可以只把 + 映射为无分隔符歧义的 native token，从而保留其余按键字符串结构。是否兼容 question 属于另一个 API 选择，现有证据不足以要求该别名。Windows/Linux 沿用原行为并明确当前能力边界。


来源 `cua_issues:historical/source-records/replay-200-20261108/D12-015-reaper-shifted-key-shortcuts.zh-CN.md`。

[同月目录](INDEX.md)
