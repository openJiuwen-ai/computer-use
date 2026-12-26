---
topics: ["window-observation", "verification"]
sources: ["cua-docs:qt-combobox-first-use-validation-20261103.zh-CN.md"]
---

# Qt 下拉框首次 AX 操作：最小场景验证与修复边界

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

在实际 macOS Cocoa 环境中，普通 Qt 6.8.0 QComboBox 无需先经过鼠标点击，首次 AXPress 和 AXShowMenu 都能打开菜单。SDK 与独立原生 AX 派发结果一致，后续 SDK 读取没有关闭菜单。 因而没有依据把所有 Qt 下拉框、所有 AXMenuButton 或所有 click 改成鼠标优先。

只给同一个普通 QComboBox 增加一个应用事件过滤器——在该控件首次收到 MouseButtonPress 时填充选项——就能复现完整差异：AX 动作存在且返回成功，但首次不展开；点击其他控件无效；定向鼠标点击自身后展开；关闭后 AX 可以重新展开。

## 机制与选择

日期：2026-11-03。承接 腾讯会议重复菜单前序链排查 第 11 节。用户本轮要求先区分普通 QComboBox 与腾讯会议特有行为，再决定修复；不直接全局调整选路优先级。

最新状态：遗留，未解决，暂缓处理。 用户在后续讨论中决定“先记成遗留问题”。登记见 CU-001。保留本轮事实和产物；尚未决定或实施特判，不继续调查或修改选路。

## 验证及边界

保留普通控件当前 AX 路线。 本轮不支持扩大为 Qt、AXMenuButton、AXComboBox 或所有可见下拉触发器统一鼠标优先。原排查第 11.1 节的较宽候选必须按本轮证据收窄。

腾讯会议当前这个控件的已验证可用路线是一次定向鼠标点击自身。 曾提出按 provider／版本／原生控件身份局部选择此路线；后续讨论明确这本质上是特判，放入局部 Strategy 不能将其变成通用机制修复。当前证据尚未定位真实内部原因，撤下它作为下一步实施建议，不把它记为已接受方案。

原件 `cua-docs:qt-combobox-first-use-validation-20261103.zh-CN.md`。 内容摘要 `049bda78918a6388`。

[同月目录](INDEX.md)
