---
topics: ["target-binding", "window-observation"]
relations:
  follows: ["I_20261121_cua-0236-webkit-signed-title-coordinate"]
sources: ["cua_issues:issues/CUA-0236/issue.md#L36", "cua_issues:issues/CUA-0236/issue.md#L40", "cua_issues:issues/CUA-0236/issue.md#L48", "cua_issues:issues/CUA-0236/issue.md#L80"]
---

# [macOS] WebKit 左侧副屏负坐标使冷窗标题准备失效 · 调查与处置补记

原卡 `CUA-0236` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

使用准确 PID、原 WID 及有符号屏幕坐标构造定向标题按放

原件 `cua_issues:issues/CUA-0236/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

8402553f… 实载一次可信全选及完整准备与业务配对，35 份样本覆盖公共调用；返回约 176 ms 后物理 HID 变化

原件 `cua_issues:issues/CUA-0236/issue.md#L40`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

副屏负 Quartz 坐标造成键盘标题准备误拒

super+a 零业务键并报 pointer coordinates must be nonnegative。

原 WebKit 标题中心在左屏 (-1827,328)。

已定位的全局有符号坐标被当图片或窗内坐标重新解析。

原件 `cua_issues:issues/CUA-0236/issue.md#L48`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

WebKit 定向按键准备将负屏幕坐标当作图像坐标拒绝

合法的元素及窗口 ⌘A 都报 pointer coordinates must be nonnegative，按键未派发。

在含负坐标显示区布置同一 WKWebView，点击正文后单次发定向全选。

标题栏准备将 AX 屏幕坐标传入约束非负的指针请求。日志未记录当时实际点。

原件 `cua_issues:issues/CUA-0236/issue.md#L80`。

[原记录 · \[macOS\] WebKit 左侧副屏负坐标使冷窗标题准备失效](I_20261121_cua-0236-webkit-signed-title-coordinate.md) · [同月目录](INDEX.md)
