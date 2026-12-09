---
topics: ["action-receipts", "agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/MCP-OUTPUT-01-action-receipt-block-quota.md"]
---

# MCP-OUTPUT-01：连续自动动作回执耗尽输出块，动作完成后中断批次

原始问题快照 `MCP-OUTPUT-01-action-receipt-block-quota`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

状态：项目输出块阈值机制已修复并集成c6415976；离线红绿和真实TextEdit150输入验收均由执行者核查通过，待root独立审核。priority: 3，仅针对可恢复的MCP回执输出中断。原案错误监视器另计模型选择问题，本修复不关闭Kdenlive monitor问题，不将本卡解释为native错目标或抢占宿主。

D12-032，2026-10-29-macos-vm-development-107-9453，冻结runtime9453。原请求045是一次左键click、Home、150次Right方向键及尾部read(both)，不是150次鼠标右键。executionId45实际派发129次（1click、1Home、127Right），全部cleanup complete、confirmation unavailable。第129次动作已完成后，MCP因128独立输出块拒绝自动回执并终止Python批次，余23次Right及尾部read未执行。


来源 `cua_issues:historical/source-records/cua-dataset/MCP-OUTPUT-01-action-receipt-block-quota.md`。

[同月目录](INDEX.md)
