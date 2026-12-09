---
topics: ["documentation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-INPUT-01-firefox-search-identity.md"]
---

# VMRUN-INPUT-01：Firefox 设置搜索首字后文档上下文身份拒绝

原始问题快照 `VMRUN-INPUT-01-firefox-search-identity`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

原 run：runs/2026-10-29-macos-vm-retry-D01-049-01/tasks/D01-049；正常候选 driver 5667326cc543b256b46bb772c6676fd92818d88adc75add075930970b43a1a47，DIAGNOSE_INPUT=0、DIAGNOSE_KEYBOARD_REFUSAL=1、exclusive。部署与 flags 绑定由 scheduler 封存。

客户端 mcp-a0f2751eae8a-003.json 读到 Firefox 原根窗口0/native80、PID1037。搜索字段公开87/native qhw6yloutme5:t96，AXTextField/AXSearchField，值空、选区(0,0)。其文档上下文公开39/native qhw6yloutme5:t45，AXWebArea；地址栏是 about:preferences#privacy，文档 AXURL 的 CFURL absoluteString 是 about:preferences%23privacy。


## 定位或复核

Root批准修正计划后，manager独占授worker02新run 2026-10-30-macos-vm-repair-firefox-input-firsteffect-01。MCP ff0acb0316cd-001实核8137d9cf、driver593b887c…、manifest2fbcbaab…、全部3104files/288sources及完整env，DOCUMENT_IDENTITY1/INPUT0/exclusive/POINTER0真实成立。使用批准最终组合包，未用独立99ac旧候选替代，未触worker01/宿主GUI。

唯一core009从fresh原搜索128(t137)调用typeText代理replace；010同一个原Element真实新read为完整代理/UTF16[2,2)，011同原Window0真实App新read为searchResults及搜索结果/连接与软件安全。未补输、paste、Return/focus救援、换field或另起helper。原字段pre/post保持同native t137；直接WebArea因严格位置身份重新观察编号为t372/public365，未把新编号当Doc重建证据。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-INPUT-01-firefox-search-identity.md`。

[同月目录](INDEX.md)
