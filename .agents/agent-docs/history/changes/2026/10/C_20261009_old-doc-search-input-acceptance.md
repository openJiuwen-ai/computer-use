---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/search-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 搜索输入的编辑事件（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

字体册的搜索框通过 typeText("Helvetica", {replace:true}) 显示了正确文字，但列表仍显示全部字体；正常按键输入后才过滤为 Helvetica 和 Helvetica Neue。活动监视器中，原生全文替换为空后搜索框已空，列表却保留旧过滤结果；等待刷新仍未恢复。

这两个任务最终由模型绕行完成，不应据此判定原接口正常。回执验证的是文字值，业务过滤状态与之不同。

## 机制与选择

原生全文替换直接设置 AXSelectedText／AXValue，可能没有产生应用正常编辑时接收的事件。Apple 的搜索框说明区分按键触发与 Return／按钮触发的搜索；即时搜索设置也依赖文字变化通知。因此可写属性和值回读不足以证明过滤已执行。

用没有任何 AX 覆写的 AppKit NSSearchField 复现：旧后端将值变为 Helvetica，文字编辑回调为 0，实际搜索结果仍为空。回车在这个原生夹具中可以提交；在真实字体册中并未解决最初的问题，不能把补发 Return 当作通用修复。

## 验证及边界

211f665 纯归档后端在原生夹具中复现：值为 Helvetica，controlTextDidChange 次数为 0，过滤结果没有更新。

修改后正常替换产生 9 次编辑回调，最终实际结果为 Matched: Helvetica；清空产生第 10 次回调，实际结果为空查询。没有额外 Return 或手工点击清除按钮，无关输入框保持不变。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/search-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `b9e39aca86d08ce2`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/search-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)
