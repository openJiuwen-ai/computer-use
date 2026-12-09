---
topics: ["window-observation"]
relations:
  follows: ["I_20261208_0556_cua-0441-d15-056-export-submenu-scope-refusal"]
sources: ["cua_issues:issues/CUA-0441/issue.md#L42", "cua_issues:issues/CUA-0441/issue.md#L76"]
---

# [macOS] QGIS 已观察 Export 子菜单项被范围校验拒绝 · 调查与处置补记

原卡 `CUA-0441` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为目标范围验证。 优先级待证。

QGIS 原观察主树标出一个没有确认附属关系的 Window 2。待操作 Export 引用以 stale_target 在进入原生派发前被拒。同一原图层随后用应用 Layer 菜单 Save As 导出。

公开报错定位到 SDK 的元素范围查验。没有同次原生路径证明原 Qt 上下文菜单叶确实附属于已绑定 Window 0，因此无法区分漏关联和正确拒绝域外引用。

原件 `cua_issues:issues/CUA-0441/issue.md#L42`。

## 独立弹层与调用范围对照

按原卡更新日编目，段落未给出独立日期。

同版同原图层，右键回执把 Export 交付在独立弹层。显式把该元素限定到主窗口会在绑定处理拒绝，零派发，与原错误一致。显式使用观察标出的弹层编号及使用 App 范围，均通过原 open_menu 一次显示真实的 Save Features As 子项。两个原窗口保留，见证窗口一直是系统前台。原留存日志给出范围报错和弹层编号，未单独记录 Python 初始化参数，本次同版的三个调用区分了真正不匹配的范围和两种有效调用。 实机证据

原件 `cua_issues:issues/CUA-0441/issue.md#L76`。

[原记录 · \[macOS\] QGIS 已观察 Export 子菜单项被范围校验拒绝](I_20261208_0556_cua-0441-d15-056-export-submenu-scope-refusal.md) · [同月目录](INDEX.md)
