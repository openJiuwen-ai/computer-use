---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/structured-delivery-diff-20261021.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 结构化展示 diff 修复与验收（2026-10-21）

研发或验收记录。日期 2026-10-21 采用来源文件或批次日期。

最近 ReAct 腾讯会议执行中的 19 份有树观察，包含窗口树、补充原生事实提示、窗口上下文菜单等多个段落。旧 diff 在交付时反解析最终字符串：将补充说明视作 footer，随后遇到菜单节点便判为不可解析，退回 full。因此，连续读取甚至同一份观察与自身比较，也无法得到 unchanged。

另一个独立原因是模型显式执行 print(state.text)。这个字段按 SDK 合同始终为本次有界观察的完整文本，打印后自动交付会去重。本轮保留此合同；普通读取使用 await app.read() 即可自动选择 full／diff／unchanged。

## 验证及边界

从 editable 当前源码运行，基准提交 e6a1dcec94ffd29222940621f0a7842d1d725e8a；修复当时尚未提交。

全量 unittest discover -s tests · 1,956 项，通过；其中 95 项按平台／环境条件跳过

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/structured-delivery-diff-20261021.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `32516bdef6930a0b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/archive/acceptance/2026-10/read/structured-delivery-diff-20261021.zh-CN.md)

[同月目录](INDEX.md)
