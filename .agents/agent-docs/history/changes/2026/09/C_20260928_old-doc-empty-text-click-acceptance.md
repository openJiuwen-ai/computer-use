---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/empty-text-click-acceptance.zh-CN.md", "document-revision:52c27a7e72e188838ce9a0de1c4289a7bad69b4a"]
---

# 空文本点击与跨段选区验收

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

目标是让模型表达“点击这个空段落”时，在后端有确证且符合该控件语义的情况下建立插入点，而不要求模型先拼接方向键来取消遗留选区。这项改动只处理一个已复现的机制：输入焦点已经在空文本节点，不代表整篇文档的非空选区已经取消。

## 验证及边界

旧版复现的5,089个样本覆盖执行首尾，最大间隔55ms；前台Codex、指针、修饰键和剪贴板均未观察到变化。采样不能证明采样间没有瞬时变化或窗口遮挡。

候选原生夹具共6,836个样本，最大间隔57ms，覆盖该10次调用，四项均未观察到变化。四种模式的最终应用内oracle保存于 manual-cleanup.json；根代理核对四个自建可执行文件归属后，仅对其PID发送SIGTERM，未关闭LibreOffice。清理不混入上述SDK功能证据。

原件涉及 旧版真实复现、实现范围、原生夹具与独立效果依据、真实应用回归和桌面边界、自动五模式回归。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/empty-text-click-acceptance.zh-CN.md`。 版本 `52c27a7e72e188838ce9a0de1c4289a7bad69b4a`。 内容摘要 `24314954d1f4e25e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/52c27a7e72e188838ce9a0de1c4289a7bad69b4a/docs/archive/acceptance/empty-text-click-acceptance.zh-CN.md)

[同月目录](INDEX.md)
