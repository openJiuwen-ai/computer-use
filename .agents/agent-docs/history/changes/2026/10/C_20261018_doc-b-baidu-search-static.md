---
topics: ["input-routing"]
relations:
  related: ["I_20261018_cua-0006"]
sources: ["cua_issues:issues/CUA-0006/evidence/20261018-B-sync-diagnosis/b-baidu-search-static.md"]
---

# 百度8.8.8搜索输入与延后导航：静态研究

研发或验收记录。日期 2026-10-18 采用来源文件或批次日期。

该发布包确有不需要Return的延后搜索路径，而且外层文本栏和浮层文本区各有一条。 外层tag-input监听每次keyup，等待1600ms，再经400ms debounce提交搜索事件；内层ModeInput在input时、满足autoSearch条件下等待2000ms，再经400ms debounce提交。父组件处理搜索事件后使用Vue Router切换到search路由，条件成立时重定向searchNew。因而“输入完成时原AXTextField仍可读到新值，稍后已显示结果页”可以由应用自身明确实现解释。

这是静态实现已确认、此次运行归因仍待证。没有当前运行的DOM事件、定时器触发或IPC接收日志，不能说本次SYNCBA1一定经过哪条路径，也不以它证明图树在同一时刻一致。若本次545输入走key_sequence，其每字符keyup与外层路径相符；若走AX setter／native_text_edit，不能凭这段代码推断实际产生keyup或input。

## 机制与选择

在所定位的搜索组件内：

外层focus／blur主要setFocus并emit focusChange；父onFocusChanged刷新配置与统计。showDialog watcher在新版本、isFocus状态下打开浮层并nextTick聚焦modeInput，解释“聚焦外入口后出现新textarea”的合法界面路径候选。

原件 `cua_issues:issues/CUA-0006/evidence/20261018-B-sync-diagnosis/b-baidu-search-static.md`。 内容摘要 `b3e520b6c3a41ce9`。

[相关 · \[macOS\] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界](../../../issues/2026/10/I_20261018_cua-0006.md) · [同月目录](INDEX.md)
