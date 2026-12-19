---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-narrator-reverse-tree-2026-10-16.zh-CN.md", "document-revision:9133f9270670e86e7d4e5df0f69547b68e7c81c8"]
---

# [Windows] Windows 讲述人逆向：树、阅读顺序与输出衔接

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

继续保留 Raw 原始事实与动作身份，在展示层使用上下文规则。 本机分类函数的 Control／Raw 并用支持将“读取事实”和“阅读展示”分开。当前 NativeRead.cs 与 NativeReadCache.cs 的 Raw 采集不宜直接替换成单一 Content／Control 根过滤。不能依据讲述人某一分类位删除原生对象或使独立动作失去引用。

修正元数据与层级保护之间的关系，仍需按语义验收。 当前 native_facts.py 将不被 known_metadata() 接受的字段作为 preserveGroup 理由；已知 IsControlElement／IsContentElement 等字段可作为有类型的事实参与组织。原生分类中同时检查角色、能力、描述和相关对象，因此不能把“false 视图标志”或“空 Name”替换成新的单条件折叠规则。未知字段、关系未完成、独立动作和范围边界仍应阻止不安全折叠。

## 验证及边界

以下文件均位于 .artifacts/rea-narrator-20261016/tree/，保留原始 MCP 结果。collect-rea-call.py 按 hub 的会话目录复制完整 JSON，避免重启后的同号调用覆盖归属。符号、类型库与 UIA 方法槽是独立辅助证据，未注入 Ghidra 成功会话。

evidence-index.json 记录每个本地回执的完整 Evidence ID、文件 SHA-256、操作和分页覆盖；verification.json 核验正文全部 Evidence ID、两组连续分页、GUID、类型库 payload 和原始二进制 SHA。核验通过，属于静态证据完整性检查，不是界面行为验收。

原件涉及 证据与复核入口、符号的适用性、资源与内部接口、系统契约的核对基线、已重建的关键路径、1. 元素分类会同时使用 Control 和 Raw 关系。

原件 `cua-programmatic-toolkit:docs/research/observation/windows-narrator-reverse-tree-2026-10-16.zh-CN.md`。 版本 `9133f9270670e86e7d4e5df0f69547b68e7c81c8`。 内容摘要 `cd3bd6b9a45916bb`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9133f9270670e86e7d4e5df0f69547b68e7c81c8/docs/research/observation/windows-narrator-reverse-tree-2026-10-16.zh-CN.md)

[同月目录](INDEX.md)
