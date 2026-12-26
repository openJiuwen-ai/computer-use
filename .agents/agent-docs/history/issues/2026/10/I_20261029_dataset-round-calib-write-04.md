---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-calib-write-04-numbers-double-click-geometry"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-19", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-13"]
---

# [macOS] 批次复盘 · Numbers 单元格双击几何变化

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待归因。D07-012 对 C5 element.click(ClickOption(count=2)) 返回 geometry changed、可能部分执行；读取显示 C5 被选并在底栏显示公式 A5 ÷ $B$2。未重放。日志 runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-55899.jsonl。

状态依据 · 首 up 后同属公式子窗覆盖冻结点，非 frame 变化；几何放松已撤回。新候选封存，但 v2 首次在零尺寸/无父窗前置无 offer/execute。

余项 · 实际第二 down 续行未触发；诊断构建与写前拒绝不能称修复成功。

## 正式轮修复复核

改动 · 先撤回无证据几何放松；窄HID候选以原cell唯一选区/新子窗归属typed proof允许剩余第二down，未重放

验证等级 · 仅自动化

实测范围 · continuation生产event-loop/阴性与paired清理离线通过；v2实机首次因目标zero-size无合法offer，无execute

未验范围 · 真实 v2 首次调用在目标 0 尺寸/缺父窗处无合法 pointer offer、无 execute；未到首 pair 或第二 down。因此 continuation 行为仍未实机验证；CALIB-READ-03 / WRITE-06 继续独立待解。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-19`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-13`。

[相关 · CALIB-WRITE-04 Numbers 单元格双击几何变化](../11/I_20261104_src-calib-write-04-numbers-double-click-geometry.md) · [同月目录](INDEX.md)
