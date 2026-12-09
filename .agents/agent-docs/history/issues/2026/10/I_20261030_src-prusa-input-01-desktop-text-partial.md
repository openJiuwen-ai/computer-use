---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/PRUSA-INPUT-01-desktop-text-partial.md"]
---

# PRUSA-INPUT-01 — Desktop数字输入首字符后keyboard window未确认

原始问题快照 `PRUSA-INPUT-01-desktop-text-partial`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

状态：文本准入预算机制已修复并实机验证，合入6d8ddeec；历史A精确原因及独立按键组合问题仍保留。不能直接并入GoTo选择职责或Firefox文档身份修复。

D15-050/development-81、PrusaSlicer2.9.6、70ad/68e exclusive。client070原请求Computer.typeText('20')→Return→read。唯一typeText返回input_unavailable/partial：the observed keyboard window cannot be confirmed。随后071独立桌面图Height range实际值2；后续072明确对已观察接收者补0并提交（分开的人工补救，不是原首效）。原070的后两语句未执行，不能计为Return/read已调用。


## 定位或复核

最终405＋4e完整候选经生产红绿、独审和共享Input相邻回归后，B03在原19411／同Height编辑从真实全选1.00开始，唯一Computer.typeText20完整显示未提交20，四个HID事件全部返回，cleanup complete、pending为空。第二字符前同次AX copy耗时106.829ms，250ms设置status0且返回原window1128；支持允许合法迟响应的预算机制。派发后的50ms观察仍有cannotComplete，维护未知不倒退已完成写入。

修复已原子合入Root6d8ddeec，完整tracked tree与实测4e一致；Root重建／严格签名／冻结及MCP无输入探测通过。只在Pair唯一owner证明释放后给Desktop text一次query min(250ms,原remaining)，前后物理空闲、原目标／模式／期限守卫保持；观察、key chord及App／Element路线保留原策略，没有query重试、正文重放或App名称规则。


来源 `cua_issues:historical/source-records/cua-dataset/PRUSA-INPUT-01-desktop-text-partial.md`。

[同月目录](INDEX.md)
