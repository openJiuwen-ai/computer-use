---
topics: ["window-observation", "verification"]
sources: ["cua_issues:windows/GA-readiness.md"]
---

# [Windows] Windows GA 测试缺口总览

研发或验收记录。日期 2026-11-16 采用来源标明的日期。

当前证据不足以判定 GA。已发现 10 个独立问题：9 个根因已确认并进入 ready，1 个仍 diagnosing。尚无修复候选交接，所有记录都是固定原安装的发现、诊断和对照，不能计为修复验收。

测试基线为正式安装到 Codex 的 cua_toolkit MCP，非 editable wheel 0.0.1，源码提交 9133f9270670e86e7d4e5df0f69547b68e7c81c8；Windows 11 10.0.26200，exclusive。对照使用 Codex Computer Use 插件 26.1007.71326 的 node_repl / @oai/sky，helper 独立版本未知。未改产品实现、未替换为开发导入。

## 验证及边界

用户已明确允许本会话自行验收。最新为9项fixed、1项accepted_limitation；0005仍verifying，0009/0012仍diagnosing，新0014为ready/P3。0004的三轮原生日历、相邻边界和真实Explorer菜单回归均已完成关闭。主报告见当前C6验收，前文阶段状态保留为历史。

只读管理员探针实际运行但仍无法打开GameInput目标进程，权限根因未定。已确认异常前台是消息窗口，并以显式SDK系统入口+Escape在三个故障样本恢复后完成真实普通输入，随后验证现有Outlook/腾讯前台读取。该路线尚未集成后端，不算0009机制修复；C5原例三新环境通过后又在RichEdit末尾换行相邻检查失败。设备采集边界0012、错误归因0014与完整场景输入验收也未完成。仍未达到GA，没有扩大跨平台或发布集成结论。

原件涉及 2026-11-16 腾讯会议预定回溯、2026-11-16 DeepAgent 日志回溯、2026-10-19 C18 状态（历史）、2026-10-19 C17（历史）、2026-10-19 C15 验收及诊断（历史）、2026-10-19 C14 诊断完成（历史）。

原件 `cua_issues:windows/GA-readiness.md`。 内容摘要 `b3a9f8180b847544`。

[同月目录](INDEX.md)
