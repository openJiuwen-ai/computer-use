---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-INPUTSOURCE-AXPRESS-01-sidebar-child-no-selection.md"]
---

# [macOS] MACOS-INPUTSOURCE-AXPRESS-01：输入源列表 child 的 AXPress 未改变选择

原始问题快照 `MACOS-INPUTSOURCE-AXPRESS-01-sidebar-child-no-selection`。日期 2026-11-03 采用原件引用的最早有日期批次。

## 来源所载现象

worker02 macOS26.5.2/25F84、SDK0b3212/driver084ac。临时 U.S. 已存在；Input Sources 编辑器当前 Settings 列表选中 ABC，current OS source 也为 ABC。一回 settings.element(1450).click() 操作树中声明 clickable 的 U.S. unknown child。native 选择 macos.axAction.AXPress 并返回；dispatch=dispatched、confirmation=unavailable、cleanup=complete，未发鼠标或键盘事件。

回执准确保留效果未确认，没有自动换路或重放。不能因为 provider 声明 AXPress 及返回成功而宣称已选中 U.S.；也未证明该 unknown child 的 AXPress 必须等价于其父 row 的选择语义。恢复时先读取完整新桌面 034，模型明确点击可见 U.S. 行 035 并观察到 U.S. selected，再正常 Remove；这是显式恢复操作，不能把成功覆盖原 AXPress 负例。


## 定位或复核

根因落在 native click offer 采样／动作 admission：对可证明不含独立状态的 opaque leaf，provider 声明并成功返回的 AXPress 不能证明其实现了用户点击选中所在行的意图。NativeRowContentClickPolicy 仅在原 leaf → 唯一 child 的 cell → 唯一 cell 的 outline row 关系及无独立状态均有证据、原点严格命中且纯后台窗口定向点击已 ready 时，使默认 AXPress 不获 admission，保留原元素绑定并选择原点的定向点击；


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-INPUTSOURCE-AXPRESS-01-sidebar-child-no-selection.md`。

[同月目录](INDEX.md)
