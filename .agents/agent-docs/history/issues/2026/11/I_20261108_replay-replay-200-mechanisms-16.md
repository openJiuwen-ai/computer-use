---
topics: ["window-observation"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#16"]
---

# REAPER 菜单显示的加号和问号快捷键不能正确编码

200 项回放的历史复盘。按来源文件或批次日期登记。

显示字形对应的 shifted key 快捷键无法按出。

REAPER 的 View → Zoom 有启用的 Zoom in，公开菜单树显示 Shortcut: "+"。独立读取为元素 64，模型后来取得的是 261。相邻的 Zoom to selected media items 是另一项命令，显示 _。见与。

模型工具调用 7 的第一条 app.press_key('+', window=0) 在 1.35 ms 内报 unsupported key or modifiers 和 Effect: none，因此后续坐标操作也未执行。调用 8、9 发出了 unshifted =，该回执只确认键盘派发。原运行没有 shift+= 对照。模型后续的 app.press_key('?') 同样被本地语法拒绝。见、及。

Inkscape 的 question 是模型尝试的名称，当前 SDK 从未承诺该名称。该调用被本地拒绝，后来尝试了现有的 shift+/。D12-015 拒绝实际显示符号 ? 才是同机制的强证据。D12-015 还尝试用 shift+- 代替 _，派发后出现 Move item ignoring time selection 与 project [modified]。这不足以确定因果，但不能据此宣称正确执行缩放。见、

来源 `cua_issues:historical/replay-200-mechanisms.md#16`。

[同月目录](INDEX.md)
