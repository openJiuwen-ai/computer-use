---
topics: ["foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/PRUSA-KEY-01-held-shortcut-focus-query.md"]
---

# PRUSA-KEY-01：选择快捷键在修饰键后因焦点查询未知而部分执行

原始问题快照 `PRUSA-KEY-01-held-shortcut-focus-query`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

原及HELD01确在CmdDown后50ms focused query cannotComplete，A未发/放键完整；通用预算已集成但新完整chord在不同编辑入口仍无已证全选，payload-only相邻消费者有反证。


## 定位或复核

2fc/3193中唯一正常Cmd+A实际发送完整4事件，4次keyDispatchAdmission均AX成功、窗口1128，耗时0.153042/0.087333/0.075750/0.059583ms。250ms是单次消息上限，不是固定等待；本次未覆盖超过原50ms的admission。释放后的维护查询52.004542ms/cannotComplete单列，不混成派发前失败。cleanup完整、pending空。

Root独核30个文件及439,552B完整raw，亲看pre/post：Height20、未见全选、PNG相同；另一次零输入延迟观察在原input返回873.954852秒后仍未见全选。不能由竖线外观认定真实编辑器或由延迟图证明从未发生瞬态效果。本次点击数字内部，与历史Edit铅笔/已有编辑态不同，实际receiver未证，模型起点与项目消费原因均保留未知。


来源 `cua_issues:historical/source-records/cua-dataset/PRUSA-KEY-01-held-shortcut-focus-query.md`。

[同月目录](INDEX.md)
