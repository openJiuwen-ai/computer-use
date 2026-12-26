---
topics: ["action-receipts", "input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/protected-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 受保护文本框的输入回执

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-28。普通 AppKit NSSecureTextField 的输入与保存已通过；修正的是输入后的解释：系统掩码不代表输入内容错误，也不能据此确认明文正确。

## 机制与选择

用现有 Cocoa 绑定表单的第一项换成原生 NSSecureTextField，另一项仍是普通文本框。实际经 Element.typeText 替换、原生按钮保存，独立读取模型数据，中文与 emoji 逐字正确。但 AXValue 返回重复的私用掩码字符，原回执把这些字符与明文期望比较，产生“Observed text differs from the requested result”。操作并未失败；这种描述可能误导模型重复输入。

系统通过 kAXSecureTextFieldSubrole 标识这一控件，初始观察也明确显示 secure text field。本次依据该原生子角色，不匹配应用名称、字段标签或密码关键词。

## 验证及边界

环境为 SIP 开启的 macOS 26.5.2／Apple Silicon 独立虚拟机，shared 且显式开启临时前台辅助。测试仅使用自有原生夹具及固定的非秘密测试文字，不访问真实账号。

修复前：输入和保存功能通过，但回执误把掩码描述为值不匹配；原证据保留。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/protected-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `52facb924bc7f4cb`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/protected-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)
