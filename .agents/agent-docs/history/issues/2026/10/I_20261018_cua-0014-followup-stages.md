---
topics: ["input-routing", "foreground"]
relations:
  follows: ["I_20261018_cua-0014"]
sources: ["cua_issues:windows/issues/CUA-0014/issue.md#L38", "cua_issues:windows/issues/CUA-0014/issue.md#L40"]
---

# [Windows] 非激活弹窗的坐标点被遮挡时，正确拒绝输入却错误报告需要前台激活 · 调查与处置补记

原卡 `CUA-0014` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 验收要求

原段落标明的日期。

优化端：最小自有弹窗已经在 C6 复现，元素点击和坐标点击均误报非激活准备，实际回调 0。C7 已实施并冻结，原生和公共 SDK 模拟边界测试通过，交接同会话自验；具体候选及未完成实机条件见 fix.md，尚未关闭。

原件 `cua_issues:windows/issues/CUA-0014/issue.md#L38`。

## 验收要求

原段落标明的日期。

冻结后自验完成：三个新原生夹具／执行环境，以及同一现有 Explorer 的三个新菜单、新遮挡进程、实际属性打开／取消循环通过。完整测试 1644 通过、76 跳过。原问题坐标诊断已固定；真实 Explorer 元素操作仍先被独立归属守卫拒绝，不计作该路线通过。截图点击兜底仅在 SDK 移除遮挡、重读当前图像并确认点可达后 verified。详见 verification.md；优化端据此按 fixed 关闭。没有把本项或夹具准备成功写成整体 GA。

原件 `cua_issues:windows/issues/CUA-0014/issue.md#L40`。

[原记录 · \[Windows\] 非激活弹窗的坐标点被遮挡时，正确拒绝输入却错误报告需要前台激活](I_20261018_cua-0014.md) · [同月目录](INDEX.md)
