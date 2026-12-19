---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/cua-driver-hammerspoon-compression-2026-10-13.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# cua-driver 与 Hammerspoon：无障碍树精简方案复核

设计或调查。日期 2026-10-13 采用来源标明的日期。

cua-driver 有面向 Agent 的精简，但不是保留全部原始事实的语义压缩器；Hammerspoon 的 hs.axuielement 提供原始 AX 对象和关系遍历，没有提供同类模型展示压缩器。

cua-driver · 平台采集时筛选节点；文本去重；菜单收起；公共层选择返回格式、减少诊断、限制读取量 · 展示与操作引用分离；减少两套表示的重复；明确未完整读取；保留可查询的结构化状态 · 按角色直接跳过容器；字符串包含即去重；文本和结构化结果信息不等价；限制读取量不等于无损压缩

## 机制与选择

日期：2026-10-13。范围：full 观察的采集、结构保留与模型展示。本次为固定版本的源码研究，没有运行这两个项目做新的界面对照，也没有修改本项目的产品实现；不讨论 diff 和输入策略。

对应方案：v5 full 展示优化讨论。Codex 的实现证据另见 full 展示静态逆向。

## 验证及边界

菜单未展开、预算耗尽、节点错误、窗口范围过滤，均应有准确的读取状态。这些机制对效率有用，但不能计入“同一批事实的无损压缩率”。

后续先在同一份可重放原始事实上比较输出，再进行实际应用验证。至少覆盖：

原件 `cua-programmatic-toolkit:docs/research/observation/cua-driver-hammerspoon-compression-2026-10-13.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `3779282e59e1f0e9`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/observation/cua-driver-hammerspoon-compression-2026-10-13.zh-CN.md)

[同月目录](INDEX.md)
