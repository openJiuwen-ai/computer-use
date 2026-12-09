---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/proposals/stable-element-locating.zh-CN.md", "document-revision:da3bf13bdae2007f45626ff486c107c294f3a1f2"]
---

# 按树层级稳定定位控件：实现方案

设计或调查。日期 2026-09-30 采用Git 提交日期。

状态：历史实现方案。2026-09-28 已落地经过取舍的最小版本，现行契约以Agent API和后端协议为准。主要差异：App.find(path) 同步创建复用查询，每次操作重新解析；隐藏 findElement 支持只读等待，不使用下面原提案的立即返回 Promise 语义。当前 name 采用原生 title/description/关联标签，查询直接读取原生属性；本文其余内容保留作为早期方案，不表示全部已实现。

核心方案是：经验保存“在哪个语义容器里找什么”，每次执行在已确认窗口中逐级解析，得到这一次的 Element，再调用已有操作。 例如保存“文件 → 打开文件夹”，而不是保存某次观察中的数字编号。

## 验证及边界

先用不依赖业务应用名称的原生测试窗口验证机制，再回到计算器和实际菜单任务。不能只验证调用未抛错。

不同菜单都有“打开文件夹” · 指定“文件”路径只执行文件菜单中的命令

原件 `cua-programmatic-toolkit:docs/proposals/stable-element-locating.zh-CN.md`。 版本 `da3bf13bdae2007f45626ff486c107c294f3a1f2`。 内容摘要 `8b1d939d1e77497b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/da3bf13bdae2007f45626ff486c107c294f3a1f2/docs/proposals/stable-element-locating.zh-CN.md)

[同月目录](INDEX.md)
