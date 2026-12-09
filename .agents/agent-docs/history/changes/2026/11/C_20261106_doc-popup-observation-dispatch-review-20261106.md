---
topics: ["action-receipts", "window-observation"]
relations:
  related: ["I_20261106_cua-0087-popup-fixed-parent-only-descendants", "I_20261106_cua-0088-popup-app-main-omits-related", "I_20261106_cua-0089-popup-directory-lookup-input-inconsistent", "I_20261106_cua-0090-popup-notification-missing-capability", "I_20261106_cua-0091-popup-late-event-read-race", "I_20261106_cua-0092-popup-axis-object-raised-as-window", "I_20261106_cua-0367-popup-write-filters-menu-surfaces", "I_20261106_cua-0368-popup-composite-clears-valid-image-mapping", "I_20261106_cua-0369-popup-native-lifetime-vs-presentation", "I_20261106_cua-0370-popup-host-physical-menu-evidence-split", "I_20261106_cua-0371-popup-foreground-continuity", "I_20261106_cua-0372-popup-duplicate-content"]
sources: ["cua-docs:popup-observation-dispatch-review-20261106.zh-CN.md"]
---

# Window 治理合并后：弹窗、菜单的发现、观察与操作链路审查

研发或验收记录。日期 2026-11-06 采用来源标明的日期。

Window 治理已经解决公开入口和对象绑定的一部分问题：现在通过 App 的 window= 参数限定操作，不再维护公开 Window 对象；窗口编号、原生身份、元素引用及每窗口图像仍由内部状态管理。读取另一窗口不会自然把旧 Element 或已保留的图像 Target 改绑过去。

但弹出界面的完整链路尚未闭合。“目录发现了它”“模型收到它的内容”“模型有明确入口选中它”“输入确实能投给它”“交互结束后妥善清理”仍由不同证据与条件分别决定。 它们并不天然等价，当前几处衔接确实会损失能力。

## 机制与选择

图中的对象写后读取是当前调用内的观察后缀，不是模型又发起一次工具调用，也不是后台持续轮询。全局输入之后的显式读取不经过同一 RelatedRead，这一区别是当前问题的重要来源。

本轮未执行这些验证。实现时按仓库要求，为发现的问题建立修复前失败、修复后通过的最小回归，并检查相邻正常行为；最后仍需真实完整操作链。

## 验证及边界

公共请求范围、RelatedRead、CollectionPlan、图像组合、交付记账与 MCP 合并适用于三端，修正这些代码时需保护三端合同。

Windows 当前从原生可见 HWND 目录及独立 UIA 补充来源取得候选，使用明确 owner 关系关联窗口；Linux 从桌面窗口与 AT-SPI 取得候选，使用 transient／显式子窗口关系关联。两端目录目前通常将这些成员编码为普通 window，不应把 macOS 的 AXMenuBar 分类或 Qt AX 归属形状推广过去。它们同样存在“窗口枚举、呈现、内容、输入接收者”不同层次，但具体原生修复需独立核实。

原件 `cua-docs:popup-observation-dispatch-review-20261106.zh-CN.md`。 内容摘要 `6e5ba35464647b42`。

[相关 · 固定父窗读取只显示已确认后代，未定附属对象仅有目录](../../../issues/2026/11/I_20261106_cua-0087-popup-fixed-parent-only-descendants.md) · [相关 · 默认 App read 与全局输入回执可能漏掉正在交互的弹层](../../../issues/2026/11/I_20261106_cua-0088-popup-app-main-omits-related.md) · [相关 · 目录、名称查找、键盘和图像候选范围不一致](../../../issues/2026/11/I_20261106_cua-0089-popup-directory-lookup-input-inconsistent.md) · [同月目录](INDEX.md)
