---
topics: ["input-routing", "window-observation"]
relations:
  follows: ["I_20261208_0617_cua-0443-d11-008-gimp-blend-popup-dispatched-without-effect"]
sources: ["cua_issues:issues/CUA-0443/issue.md#L42", "cua_issues:issues/CUA-0443/issue.md#L77"]
---

# [macOS] GIMP 混合模式菜单定向点击 Overlay 后仍为 Normal · 调查与处置补记

原卡 `CUA-0443` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为GTK 菜单派发后的选择。 优先级待证。

原 Overlay 像素的定向点击已派发并使菜单收起，但图层模式仍为 Normal。同一像素的显式全局鼠标点击成功选择 Overlay，最终 XCF 和像素一致。

原记录可定位到跟踪或按放消费阶段。GIMP JPEG 独立对照已经证明某个 GTK 窗口会依赖物理指针，但实验没有绑定此菜单项，两种症状尚不能共用根因。

原件 `cua_issues:issues/CUA-0443/issue.md#L42`。

## 同一菜单的原生指针对照

按原卡更新日编目，段落未给出独立日期。

使用已校验的 GIMP 2.10.38、原 XCF 工作副本及同一 Highlight 图层菜单项。目标应用在三个输入对照的派发前后均是系统前台。用相同菜单像素 (32, 386)，只送窗口定向按放时菜单仍选 Normal；同一个位置的一次显式全局点击选到 Overlay。第三轮先将真实指针移动到经 WindowServer 确认的原弹窗收件点，再执行同样的窗口定向点击，成功选到 Overlay。真实指针已归还。此对照把差异定位到菜单的真实指针进入和跟踪条件。 三条原操作回执及像素证据

实际保存的隔离 XCF 中 Highlight 模式为 23，两组邻接图层保持原值 28，源摘要相同。GTK Quartz 菜单处理依赖同一菜单的事件跟踪。当定向点击无法建立该条件，一次显式 Computer.click 可恢复，作用范围限于已确认的菜单。整理为已接受应用限制，保留定向操作的桌面模式。 GTK 菜单按放处理 · Quartz 指针路径

原件 `cua_issues:issues/CUA-0443/issue.md#L77`。

[原记录 · \[macOS\] GIMP 混合模式菜单定向点击 Overlay 后仍为 Normal](I_20261208_0617_cua-0443-d11-008-gimp-blend-popup-dispatched-without-effect.md) · [同月目录](INDEX.md)
