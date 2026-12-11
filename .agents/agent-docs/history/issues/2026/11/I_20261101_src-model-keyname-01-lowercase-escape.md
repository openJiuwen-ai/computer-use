---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/MODEL-KEYNAME-01-lowercase-escape.md"]
---

# MODEL-KEYNAME-01：按键名称大小写不符合接口合同

原始问题快照 `MODEL-KEYNAME-01-lowercase-escape`。日期 2026-11-01 采用来源标明的日期。

## 来源所载现象

状态：模型参数已纠正，无项目补丁。

Finder03准备client004请求oldFinder.pressKey('escape')，公开接口明确拒绝unsupported key，并列出支持的Escape，effect为no action dispatched。执行者保留后态，client005改为文档中的'Escape'后正常取消已封测试Go面板。原无派发与纠正均保留，未盲重放已发送动作，不将它算作原Computer literal操作的项目失败。


来源 `cua_issues:historical/source-records/cua-dataset/MODEL-KEYNAME-01-lowercase-escape.md`。

[同月目录](INDEX.md)
