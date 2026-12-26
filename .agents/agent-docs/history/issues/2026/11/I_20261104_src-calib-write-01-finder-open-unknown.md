---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-WRITE-01-finder-open-unknown.md"]
---

# CALIB-WRITE-01 Finder 打开返回未知效果

原始问题快照 `CALIB-WRITE-01-finder-open-unknown`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：应用或系统；归因证据：已确认。

新原生窄span明确AXOpen已调用后回-25205且FIRST后态已打开，SDK准确保留unknown并不重放；不可靠回执位于AX提供侧，非SDK把成功码改成错误。


## 定位或复核

状态：待归因。D02-001 中对 Atlas-Project 的元素执行 performAction("打开") 返回 AX error -25205，效果未知；下一次读取确认已进入该文件夹。未重放。证据：runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-36564.jsonl。

D06-058：Finder 中 Quarterly.pdf 的 performAction("打开") 同样返回 AX -25205、效果可能，随后的桌面观察确认 WPS 已打开该 PDF；未重放。关联 执行证据，状态仍待归因。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-WRITE-01-finder-open-unknown.md`。

[同月目录](INDEX.md)
