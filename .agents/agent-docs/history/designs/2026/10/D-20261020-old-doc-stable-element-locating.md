---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-09/stable-element-locating.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# 按树层级稳定定位控件：实现方案

设计或调查。日期 2026-10-20 采用Git 提交日期。

> 阶段方案归档：保留原方案和当时状态，不表示所有目标均已实现。当前算法见总体设计，调用契约见 Agent API。

状态：历史实现方案。2026-09-28 已落地经过取舍的最小版本，现行契约以Agent API和后端协议为准。主要差异：App.find(path) 同步创建复用查询，每次操作重新解析；隐藏 findElement 支持只读等待，不使用下面原提案的立即返回 Promise 语义。当前 name 采用原生 title/description/关联标签，查询直接读取原生属性；本文其余内容保留作为早期方案，不表示全部已实现。

## 验证及边界

先用不依赖业务应用名称的原生测试窗口验证机制，再回到计算器和实际菜单任务。不能只验证调用未抛错。

不同菜单都有“打开文件夹” · 指定“文件”路径只执行文件菜单中的命令

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-09/stable-element-locating.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `ba183693f4f91e83`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/archive/designs/2026-09/stable-element-locating.zh-CN.md)

[同月目录](INDEX.md)
