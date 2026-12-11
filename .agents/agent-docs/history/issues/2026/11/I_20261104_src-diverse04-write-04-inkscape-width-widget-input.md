---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE04-WRITE-04-inkscape-width-widget-input.md"]
---

# DIVERSE04-WRITE-04: numeric toolbar input does not change width

原始问题快照 `DIVERSE04-WRITE-04-inkscape-width-widget-input`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

合法GUI选中矩形当前完整宏首效且SVG几何确认；CLI预选导致字段灰色的新负例是无效初态。旧有效r2/ECC与Codex不同效果仍在，B/C及原ECC后来都绿，反证source/字段单变量定因。


## 定位或复核

B（仅不写键盘40/51）与C（仅HIDSystemState源）各一次plain1均把W148.000蓝选替换成1；随后不变的ECC也一次把相同公开初态替换成1。ECC复测保留private source大正ID1561812722、40=53857/51=7618、notifyKey=false，目标PID53857/窗口7618，系统前台仍13851。因此B/C正例不足以证明字段或source修复；原ECC负例、94实际通知负例及Cua正例均保留，当前判断为状态/时序相关待归因，不再继续变体或深研此点。

完整六行矩阵及每行原native traceId/行号、日志与现存PNG路径：worktree .artifacts/investigation/20261029-keyboard-route-experiments/live-interpretation.json。B run为2026-10-29-keyboard-public-fields-probe-01，C为2026-10-29-keyboard-hid-source-probe-01，原ECC复测为2026-10-29-keyboard-rebaseline-probe-01；


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE04-WRITE-04-inkscape-width-widget-input.md`。

[同月目录](INDEX.md)
