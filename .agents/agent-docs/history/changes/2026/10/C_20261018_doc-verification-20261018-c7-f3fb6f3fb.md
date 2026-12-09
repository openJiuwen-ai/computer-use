---
topics: ["window-observation", "verification"]
sources: ["cua_issues:windows/VERIFICATION-20261018-C7.md"]
---

# [Windows] Windows C7 定点验收

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

2026-10-18 Asia/Shanghai，同会话按用户授权冻结后自验。当前 10 fixed、1 accepted_limitation、1 verifying、2 diagnosing、1 ready，共 15 项；仍未达到 GA。

已修复并关闭 CUA-0014：点被遮挡时保持拒绝，区分前台关系与点不可达，不再对正确 owner 前台的 NOACTIVATE popup 尝试激活或误报可能效果。变更仅为本轮 Windows 指针生产源码及其测试、文档／Skill；公共 Python 生产实现相对 C6 未变。

原件 `cua_issues:windows/VERIFICATION-20261018-C7.md`。 内容摘要 `4f5747886ffbec79`。

[同月目录](INDEX.md)
