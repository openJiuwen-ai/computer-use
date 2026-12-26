---
topics: ["window-observation"]
relations:
  follows: ["I_20261208_0645_cua-0444-d16-051-paraview-combo-press-dispatched-without-effect"]
sources: ["cua_issues:issues/CUA-0444/issue.md#L64"]
---

# [macOS] ParaView 组合框弹出项 AXPress 后未选择 vtkImageData · 调查与处置补记

原卡 `CUA-0444` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复现、修复与验收

按原卡更新日编目，段落未给出独立日期。

同版 ParaView 5.13.3 复现了 AXPress 返回成功但仍显示 Same as Input。独立原生枚举显示真正的弹窗拥有另一个 WID，属于同一进程，可见、层级为 popup、非模态，AXSubrole 为 AXUnknown。两个入口都暴露同一个实际列表。列表的直接文字成员提供 AXPress，无 AXRow 和 AXRows。旧路线因弹窗子角色和行组织排除当前原项，又按文档内容窗口的焦点要求评估鼠标，最终发出不改变选择的 AXPress。

修复范围限于独立的同进程弹窗。以同一列表的正向及反向归属、原窗口和实际命中确定路线；无明确信息的弹窗子角色需要独立 WindowServer 层级支持。精确可见的选项经弹窗 WID 派发，在准备与派发时仍校验同一窗口和原选项。无效或替换弹窗没有得到指针资格。 归属校验 · 弹窗选项 · 定向选路

同版三轮独立进程，点击前组合框均为 Same as Input。三轮各用一次原元素点击选择并在原组合框读回 vtkImageData，保持当时用户前台。一次同一弹窗坐标对照也选择了同项。单测覆盖真实弹窗层级、不同列表和互相冲突的子角色。原任务派生文件的体素校验由 CUA-0446 单独记录。 实机、源状态和测试索引

从原弹窗自身的观察编号调用一次元素点击，也实际选择了同一值，前台保持原见证应用。 弹窗观察入口

原件 `cua_issues:issues/CUA-0444/issue.md#L64`。

[原记录 · \[macOS\] ParaView 组合框弹出项 AXPress 后未选择 vtkImageData](I_20261208_0645_cua-0444-d16-051-paraview-combo-press-dispatched-without-effect.md) · [同月目录](INDEX.md)
