---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/KDENLIVE-MODAL-01-title-dropdown-scope.md"]
---

# KDENLIVE-MODAL-01：标题弹出菜单被已知模态阻挡

原始问题快照 `KDENLIVE-MODAL-01-title-dropdown-scope`。日期 2026-10-29 采用原件引用的最早有日期批次。

## 来源所载现象

原023 op754F7D24…0608：begin1627绑定popup root48／scope49／t423，inspect1628的identity、withinScope、enabled均yes，AXMenuItem的AXPress与HID候选ready，pointerHit=t423；唯一blockedBy为Title46。公共目标检查拒绝，execute0，finish1629 complete。原目录popup48为非modal、无已知window parent；Title46 modal且为focusedWindow。

原022 nodes仅两节点：root t422为AXWindow／AXDialog、AXModal=false，真实AXParent=t424（confirmed/complete），AXWindow unsupported(-25205)；菜单项t423的AXParent与AXWindow均t422、Children完整0。t424未展开，无Role／Parent／Window，不能将目录parentState none写成AXParent=nil，也不能证明Title归属。


## 定位或复核

Root重新核对warm03冻结文本：title-baseline仅列原Untitled／Rendering；Kdenlive-popup-FIRST-Title开头新增31“ Kdenlive — Save Title”。此前Root仅凭Desktop图及原Title裁剪图未见表单推断未打开，证据不充分。现保留已确认的三HID派发及新窗口目录，复核后采Native窗口、模态、焦点和图像时序；不继续为这一视觉推断增加点击补丁或重放。

原FIRST目录 · 原Title基线。


来源 `cua_issues:historical/source-records/cua-dataset/KDENLIVE-MODAL-01-title-dropdown-scope.md`。

[同月目录](INDEX.md)
