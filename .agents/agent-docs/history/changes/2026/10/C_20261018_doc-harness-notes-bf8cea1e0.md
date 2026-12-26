---
topics: ["agent-integration", "verification"]
relations:
  related: ["I_20261018_cua-0014"]
sources: ["cua_issues:windows/issues/CUA-0014/evidence/20261018-2130-C7-pointer-verification/harness-notes.md"]
---

# C7 验收中的失败和边界

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

2026-10-18 Asia/Shanghai；同会话在用户授权自行验收后冻结产品，再通过新的标准 MCP 客户端验证。所有原始失败保留，不把修正脚本后的成功倒写成首次成功。

先前完整测试的 PTY 76424 输出在上下文截断后未保存，恢复时句柄已经不存在；结果未知，不计通过。确认无旧测试进程后重新执行一次，输出保存 C7-full-unittest.log：1720 项、1644 通过、76 跳过、0 失败，413.187 秒。文档／Skill／架构检查也通过。本次明确配置 .NET 测试 SDK。

原件 `cua_issues:windows/issues/CUA-0014/evidence/20261018-2130-C7-pointer-verification/harness-notes.md`。 内容摘要 `6786399a521c09b1`。

[相关 · \[Windows\] 非激活弹窗的坐标点被遮挡时，正确拒绝输入却错误报告需要前台激活](../../../issues/2026/10/I_20261018_cua-0014.md) · [同月目录](INDEX.md)
