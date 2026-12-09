---
topics: ["target-binding"]
sources: ["cua_issues:historical/source-records/cua-dataset/KDENLIVE-INPUT-04-kdenlive-name-combo-preparation.md"]
---

# KDENLIVE-INPUT-04：Kdenlive Name 插入未建立正确接收者

原始问题快照 `KDENLIVE-INPUT-04-kdenlive-name-combo-preparation`。日期 2026-11-01 采用来源标明的日期。

## 来源所载现象

K04 新鲜事实表明原 Combo 有文本选区协议、setter 为 false／未知；缺少 setter 不等于不能接收键盘插入。Focus01 已独立验证原元素焦点准备，不能代替文字插入效果。B 在解析 Pipeline 显式增加一次可选原生 QUERY，仅原 operation／owner／primitive 获得 keyboardInsertion 资格，不改 Editable 事实、不借兄弟控件、不授权全局输入。原生 fresh 选区变化撤回资格，首正文前重验 receiver／caret，原 per-event 与 Pair 保留。

作者提交 ee8416ef、bd2a46fa、f63b27e7 已进入专用组合候选 39f05954，尚未合入稳定 Root。Native 同测试旧版编译成功后因缺资格行为红，候选 26 路径及必要相邻通过；六份实际原生输出经公共端消费，Root fresh producer 7 passed／8 subtests。Root 完整 SDK、集成、MCP、Linux／Windows portable：4155 passed、141 可选 skip、13890 subtests；质量检查 432 文件通过。受控 OS leaves 不代表真实 App 首效。


来源 `cua_issues:historical/source-records/cua-dataset/KDENLIVE-INPUT-04-kdenlive-name-combo-preparation.md`。

[同月目录](INDEX.md)
