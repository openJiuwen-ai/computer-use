---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_0601_cua-0442-d15-061-qgis-join-page-press-dispatched-without-effect"]
sources: ["cua_issues:issues/CUA-0442/issue.md#L42", "cua_issues:issues/CUA-0442/issue.md#L76", "cua_issues:issues/CUA-0442/issue.md#L82"]
---

# [macOS] QGIS 图层属性 Joins 元素点击未切换页 · 调查与处置补记

原卡 `CUA-0442` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为元素点击等价性。 P3。

同一 QGIS 图层属性页的 Joins 项被普通点击选为 AXPress，派发后仍停在 Symbology。定向点击同一项，一次切换到 Joins。

原回执、两个连续的同目标画面及最终三行连接产物确认了路线差异。修复点是 Joins 类选择控件的点击语义判定，尚无需假定所有 Qt AXPress 均不可用。

原件 `cua_issues:issues/CUA-0442/issue.md#L42`。

## Qt 列表项的桥接动作与真实目标

按原卡更新日编目，段落未给出独立日期。

原 QGIS 3.34.15 的 Joins 在实际 Qt Cocoa 进程中是有标题的 AXStaticText 叶，直接列在原 AXList 中，只有 AXPress，行没有 AXSelected，列表没有 AXSelectedChildren。原坐标的原生命中就是该叶。Qt 把 ListItem 在 macOS 投影为 AXStaticText，把 toggle 公布为 AXPress，收到 AXPress 时对 ListItem 转成 press，模型对象只实现 toggle。现有动作回执可以正常返回，页面仍未切换。 Qt 的角色和动作映射 · 动作反向映射 · 模型行为

SDK 在同一列表、正点命中、实际 Qt 控件桥和原窗口派发均已确认时优先定向鼠标，同时保留独立 AX 动作。三个独立初态均用同一个公开元素调用一次打开 Joins，主窗及独立见证应用保持，显式坐标对照效果相同。修复前同一元素只报告 AXPress 并留在 Symbology。 实机证据

原件 `cua_issues:issues/CUA-0442/issue.md#L76`。

## 按直接列表成员与准确命中选择点击路线

按原卡更新日编目，段落未给出独立日期。

最终路线只基于直接列表成员、原成员为可点击叶、同进程原生准确命中和当前已就绪的定向派发。Qt 源码用于解释 QGIS 中已观察到的 AX 动作落差。候选选择无需应用、构建号、动态库或元素标题。独立动作仍保留。最终驱动在原版 QGIS、原 parts 图层的两次独立复验中，Joins 均一次打开，独立前台保持。 最终选路实现 实机证据

原件 `cua_issues:issues/CUA-0442/issue.md#L82`。

[原记录 · \[macOS\] QGIS 图层属性 Joins 元素点击未切换页](I_20261208_0601_cua-0442-d15-061-qgis-join-page-press-dispatched-without-effect.md) · [同月目录](INDEX.md)
