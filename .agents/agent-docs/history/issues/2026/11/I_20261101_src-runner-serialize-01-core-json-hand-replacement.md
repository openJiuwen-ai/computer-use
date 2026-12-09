---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-SERIALIZE-01-core-json-hand-replacement.md"]
---

# RUNNER-SERIALIZE-01：手工替换已编码 JSON 使核心请求未发送

原始问题快照 `RUNNER-SERIALIZE-01-core-json-hand-replacement`。日期 2026-11-01 采用原件引用的最早有日期批次。

## 来源所载现象

状态：模型／测试编排问题，已修正并通过07真实发送验证。SDK文字输入仍partial，独立记于AUDACITY-INPUT-01。06的SDK输入未测试。

Audacity06 已进入本地 Export，012 前态确认 File name Untitled。执行者没有调用 renderer 填写动态 review，而是对已编码 JSON 行做 JavaScript 原始文本替换。review 内的双引号破坏外层 JSON；bridge 在调用 MCP 前 json.loads 失败。原模板请求本身可以解析，当前没有证据表明 SDK 输入实现导致失败。


## 定位或复核

V2实际payload完成校验并原样送达核心MCP，click／Cmd+A／typeText均进入执行，随后FIRST观察、inlineHost.close、resetACK与PTY exit0已封存。原组包阻断已消除；文字仅n的SDK连续性问题未解决，不把“请求发送成功”当业务成功。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-SERIALIZE-01-core-json-hand-replacement.md`。

[同月目录](INDEX.md)
