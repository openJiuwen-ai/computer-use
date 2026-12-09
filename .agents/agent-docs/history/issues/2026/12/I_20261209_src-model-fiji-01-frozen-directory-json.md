---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/MODEL-FIJI-01-frozen-directory-json.md"]
---

# MODEL-FIJI-01：调用者直接序列化只读应用目录记录

原始问题快照 `MODEL-FIJI-01-frozen-directory-json`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：调用者元数据写入用法已更正；不是 Fiji 启动、AX读取或SDK输入故障。来源D16-041独立development验证，旧分数不变。

会话7df5227b4456/003已经保存并输出新PID47151、jcmd实际user.home/prefsroot及新图像SHA，随后 json.dumps(new_apps) 遇到返回的 FrozenRecord 不能被标准JSON直接序列化而报TypeError；本步没有GUI输入。004只对既有记录使用 dict(a) 后保存目录，无重新启动或输入重放。该MCP cell错误不得倒填为身份验证失败或checkbox状态采集故障。


来源 `cua_issues:historical/source-records/cua-dataset/MODEL-FIJI-01-frozen-directory-json.md`。

[同月目录](INDEX.md)
