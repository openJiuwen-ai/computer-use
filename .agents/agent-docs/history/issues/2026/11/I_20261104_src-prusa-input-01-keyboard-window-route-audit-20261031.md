---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/PRUSA-INPUT-01-keyboard-window-route-audit-20261031.md"]
---

# PRUSA-INPUT-01：键盘窗口路线离线核对增量

原始问题快照 `PRUSA-INPUT-01-keyboard-window-route-audit-20261031`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

原Desktop focusedWindow已知→nil只可由源码分支推断；后暖诊断真实AXcannotComplete复现并另以准入预算机制修验。两次具体窗口/原query耗时不同，不能逐因追认原070。


## 定位或复核

最终405＋4e完整候选经生产红绿、独审和共享Input相邻回归后，B03在原19411／同Height编辑从真实全选1.00开始，唯一Computer.typeText20完整显示未提交20，四个HID事件全部返回，cleanup complete、pending为空。第二字符前同次AX copy耗时106.829ms，250ms设置status0且返回原window1128；支持允许合法迟响应的预算机制。派发后的50ms观察仍有cannotComplete，维护未知不倒退已完成写入。

修复已原子合入Root6d8ddeec，完整tracked tree与实测4e一致；Root重建／严格签名／冻结及MCP无输入探测通过。只在Pair唯一owner证明释放后给Desktop text一次query min(250ms,原remaining)，前后物理空闲、原目标／模式／期限守卫保持；观察、key chord及App／Element路线保留原策略，没有query重试、正文重放或App名称规则。


来源 `cua_issues:historical/source-records/cua-dataset/PRUSA-INPUT-01-keyboard-window-route-audit-20261031.md`。

[同月目录](INDEX.md)
