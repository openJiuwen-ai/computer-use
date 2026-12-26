---
topics: ["input-routing"]
relations:
  follows: ["I_20261022_cua-0023"]
sources: ["cua_issues:issues/CUA-0023/issue.md#L66"]
---

# [macOS] Calc直接单元格输入首次只到首字符后停止，已有值单元格替换也在准备拒绝 · 调查与处置补记

原卡 `CUA-0023` 中的调查与处置，按各段落注明的日期依据编入 2026-10-23。

## 2026-10-23 Codex配对补测（仅记录）

原段落标明的日期。

复制旧自有ODS到本轮calc-pair.ods，B3初值250、保护格GUARD／100、B4=350，请求替换275。P058最初B4焦点，准备后变为B3，因此不与后面的Codex直接配对。C060／P061确认同一B3报告焦点、无Cell B3内部editor、ChatGPT前台；Codex C061单次setValue返回但仍250，项目P063同原B3 replace因应用激活准备未建立而拒绝、effect possible，P064／C063仍250，邻格未变。C061人工初态中的B4是旧标签，以C060实际B3为准。

当前B3配对双方失败，但比旧R093更早落在应用激活阶段，不把两者根因强行合并。空A1指定元素普通插入在Codex原生macOS没有等价API：App.typeText为当前焦点，元素参数仅Linux；setValue为替换。该项明确记API不支持，不由多步聚焦／当前焦点输入冒充。测试副本关闭，无产品修复。

本节更新旧文中对照缺失的当前判定，不覆盖历史版本证据；状态仍为diagnosing。详见配对补测总报告，本次原件索引为evidence/codex-pairs-20261023.json。

2026-12-08 本轮后续验证。

原件 `cua_issues:issues/CUA-0023/issue.md#L66`。

[原记录 · \[macOS\] Calc直接单元格输入首次只到首字符后停止，已有值单元格替换也在准备拒绝](I_20261022_cua-0023.md) · [同月目录](INDEX.md)
