---
topics: ["window-observation", "verification", "architecture"]
relations:
  related: ["I_20261106_cua-0342-desktop-point-native-transform"]
sources: ["cua-docs:image-coordinate-contract-fix-20261106.zh-CN.md"]
---

# 统一模型截图坐标：修复与验收记录

研发或验收记录。日期 2026-11-06 采用来源标明的日期。

上一轮日志分析确认：模型在桌面截图中识别的按钮位置基本正确，但把展示图片的像素直接交给了 macOS computer.click(at=(x, y))。该接口按系统屏幕 point 直接派发，点击因此落到其他应用。腾讯会议退到后台是错位置点击的系统结果，并非 SDK 在点击后执行了前台归还。

原假设是：工具说明分别描述两种坐标，就足以让模型自行选对。实际交付却同时写着 coordinate target=Computer 和“使用展示图片像素”，又把裸 Computer.click(at=...) 放在全局操作的首个示例，给出了相互矛盾的指引。对于缩放后的多屏拼接图，模型没有必要也不应该承担屏幕原点、Retina 比例和窗口偏移换算。

## 机制与选择

日期：2026-11-06。源码：[本机路径]，develop，基于 7ac41c0db2dcd73c64f13c079407e00124051dd5 的工作区修改。本轮未提交。

## 验证及边界

证据目录：image-coordinate-contract-20261106。

新增最小回归，读取 MCP 实际发出的 2048×639 桌面 PNG 及 caption，执行 caption 中的定位与点击示例。检查展示像素回到 4096×1278 原捕获，再进入原生定位和一次全局派发；覆盖负屏幕位置。修复前因缺少正确契约失败，修复后通过。证据：修复前、修复后。

原件 `cua-docs:image-coordinate-contract-fix-20261106.zh-CN.md`。 内容摘要 `f2783845958b6922`。

[相关 · \[macOS\] 全局点击错用交付坐标，腾讯会议退到后台](../../../issues/2026/11/I_20261106_cua-0342-desktop-point-native-transform.md) · [同月目录](INDEX.md)
