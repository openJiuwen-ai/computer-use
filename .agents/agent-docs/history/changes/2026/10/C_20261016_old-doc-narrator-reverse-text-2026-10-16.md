---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-narrator-reverse-text-2026-10-16.zh-CN.md", "document-revision:9133f9270670e86e7d4e5df0f69547b68e7c81c8"]
---

# [Windows] Windows 讲述人文本读取：REA 静态逆向记录

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

原始组件 · [本机路径]，文件版本 10.0.26100.9549

实际分析副本 · .artifacts/rea-narrator-20261016/targets/SRH.dll

## 验证及边界

原始材料位于忽略目录 .artifacts/rea-narrator-20261016/，不纳入 Git：text/static-text-anchors.json、text/guid-anchors.json、text/text-symbols.json、text/uia-interface-slots.json、text/findings.json 和共享的 text/hub-calls/ 完整 MCP 响应。text/functions/ - / 提供从同一响应提取的完整伪代码、指令和摘要，便于阅读；它们不是另一次独立反编译。

共享会话已经导出为 evidence-bundle.json：32 条 Evidence、14,381,161 bytes，SHA-256 54a32227ee4b70f97cfeb137997b1b97386d102ae0e24651ebb1b70ce3527758。本文 8 个完整 Evidence ID 均已核对存在于该 bundle；没有混用首轮错误响应。

原件涉及 1. 目标、工具与证据边界、2. 公共契约与定位方法、3. 已确认的函数分支、阅读范围、控件值和模板分开处理、对象与文字通过范围端点关联、两种同名 caret 路线必须区分。

原件 `cua-programmatic-toolkit:docs/research/observation/windows-narrator-reverse-text-2026-10-16.zh-CN.md`。 版本 `9133f9270670e86e7d4e5df0f69547b68e7c81c8`。 内容摘要 `274fc1cd92356923`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9133f9270670e86e7d4e5df0f69547b68e7c81c8/docs/research/observation/windows-narrator-reverse-text-2026-10-16.zh-CN.md)

[同月目录](INDEX.md)
