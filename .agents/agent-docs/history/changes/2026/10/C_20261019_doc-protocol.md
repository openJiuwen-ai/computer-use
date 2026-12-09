---
topics: ["project-evolution"]
relations:
  related: ["I_20261019_cua-0016-0289f7439"]
sources: ["cua_issues:windows/issues/CUA-0016/evidence/20261019-C12-progress/source/docs/api/protocol.md"]
---

# Python 与原生驱动：协议 5

研发或验收记录。日期 2026-10-19 采用来源文件或批次日期。

普通 Binding 有六个必填字段：

除 session 外均可为 null，但具体组合由操作种类严格约束。rootWindow 固定工作根，surface 是当前实际界面；node 绑定原生元素，capture 绑定截图坐标。token 不透明，不由模型或调用方凭名称、PID、数字编号自行拼造。独立启动使用 {session, application} 安装项绑定，只允许 launch。

## 验证及边界

平台实现只声明其已提供能力；原生最终守卫始终必要，Python 查询与派发之间不是系统原子事务。Linux／Windows 当前按基础功能范围推进，已有分项实机证据，但不代表完整应用覆盖，见支持范围。

协议 3 原文、旧 TypeScript 声明与旧示例仅供历史对照。不要将 readApp、clickElement 等旧方法发给当前生产驱动。新增协议字段必须同步 Python 校验、实际平台声明、回执边界与合同测试，不能只改本文。

原件涉及 1. 会话信封、2. 目标与事实、3. 原生方法、4. 结果、清理与重规划、5. 版本与验证范围、编辑器位置准备（2026-10-15）。

原件 `cua_issues:windows/issues/CUA-0016/evidence/20261019-C12-progress/source/docs/api/protocol.md`。 内容摘要 `e7704e65a1154a86`。

[相关 · \[Windows\] 富文本正文读取缺少原生行范围，无法辨别可见空白行](../../../issues/2026/10/I_20261019_cua-0016-0289f7439.md) · [同月目录](INDEX.md)
