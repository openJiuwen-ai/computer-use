---
topics: ["action-receipts", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/KDENLIVE-RECEIPT-01-render-menu-axshowmenu-effect-unknown.md"]
---

# KDENLIVE-RECEIPT-01：AXShowMenu 报错但独立 Render 菜单已出现

原始问题快照 `KDENLIVE-RECEIPT-01-render-menu-axshowmenu-effect-unknown`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

AXShowMenu真实返回-25204而后独立Render菜单已出现，SDK保留unknown正确，回执异常位于原生AX边界；008旧surface零派发拒绝是另一个生命周期范围。


## 定位或复核

状态：已观察到原生报错与正向菜单效果并存，SDK 原因待归因；未修复、未作重复实验。priority：null，由 Root 维护。仅2026-11-03 development109/D12-029既有 INPUT02 调查的 owned 新工程准备阶段，不回写旧评分。

worker02／c7160651／driver6899ec68／Kdenlive26.08，新自有 PID32805、独立 --config。005 主窗交付234 menu button Render。006 仅一次元素 click，native execute734 选 macos.axAction.AXShowMenu；调用进入并返回 AXError-25204，回执 dispatch unknown／execution_unknown／cleanup complete，公开错误明确 effect unknown、未重试。


来源 `cua_issues:historical/source-records/cua-dataset/KDENLIVE-RECEIPT-01-render-menu-axshowmenu-effect-unknown.md`。

[同月目录](INDEX.md)
