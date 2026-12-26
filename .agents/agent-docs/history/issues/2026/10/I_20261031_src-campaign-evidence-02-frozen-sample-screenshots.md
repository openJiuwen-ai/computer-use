---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-EVIDENCE-02-frozen-sample-screenshots.md"]
---

# CAMPAIGN-EVIDENCE-02：同一调用的中间截图未导出

原始问题快照 `CAMPAIGN-EVIDENCE-02-frozen-sample-screenshots`。日期 2026-10-31 采用原件引用的最早有日期批次。

## 来源所载现象

状态：执行方法已补，并在后续五时点采样中验证；原作业缺失的四张截图不可恢复。归属：测试证据采集流程，不是已证 SDK 输入失败。

KEY01-ONE-CHORD-TIMED-99B5-01 在一个 SDK cell 内发送一次快捷键，随后完成 0/3/10/25/50 秒五次 read。冻结的五份目录文本、真实请求起止和 native capture ID/UTC 均保留；MCP 只自动交付了最后一张 PNG。操作者实际看了这张图，没有宣称看过另外四张。reset 后 samples 中的冻结截图字节已失效，raw/logs 只有 metadata，额外 file-only 盘点不能恢复它们。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-EVIDENCE-02-frozen-sample-screenshots.md`。

[同月目录](INDEX.md)
