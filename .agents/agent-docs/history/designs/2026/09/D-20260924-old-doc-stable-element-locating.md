---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/stable-element-locating.zh-CN.md", "document-revision:43439564b97a684a9a832891d7ab304a07e06547"]
---

# 按树层级稳定定位控件：实现方案

设计或调查。日期 2026-09-24 采用Git 提交日期。

状态：待实现。更新日期：2026-09-22。本文替代此前 App.find(query + within) 的单层祖先提案；当前已实现接口和经验包不因此改变。第一阶段经验包的实际能力见应用经验包。

核心方案是：经验保存“在哪个语义容器里找什么”，每次执行在已确认窗口中逐级解析，得到这一次的 Element，再调用已有操作。 例如保存“文件 → 打开文件夹”，而不是保存某次观察中的数字编号。

## 验证及边界

先用不依赖业务应用名称的原生测试窗口验证机制，再回到计算器和实际菜单任务。不能只验证调用未抛错。

不同菜单都有“打开文件夹” · 指定“文件”路径只执行文件菜单中的命令

原件 `cua-programmatic-toolkit:docs/stable-element-locating.zh-CN.md`。 版本 `43439564b97a684a9a832891d7ab304a07e06547`。 内容摘要 `e91494f8d8b92920`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/43439564b97a684a9a832891d7ab304a07e06547/docs/stable-element-locating.zh-CN.md)

[同月目录](INDEX.md)
