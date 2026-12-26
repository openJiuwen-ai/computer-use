---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-media-write-02-shotcut-open-action-unknown"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-92"]
---

# [macOS] 批次复盘 · MEDIA-WRITE-02: Shotcut Open File AX action reported error after opening dialog

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · observed; attribution pending. D12-057, Shotcut 26.2.26, frozen candidate 8c23, exclusive/diag0. await (await s.element(21)).click() targeted observed Open File button and returned native action returned AX error -25204; effect unknown, not retried. A subsequent desktop read showed the Shotcut Open File dialog already present. It was not clicked again; the existing dialog was selected and used to open the exported video.

状态依据 · Shotcut Open File按钮click返回AX -25204/effect unknown，随后已见打开面板；没有重点击，利用现有面板完成。D12-012 REAPER Action List Run/close与D12-015 3 files按钮也返回同类AX错误却后见dialog/menu，最终独立review明确关联本卡，不能仅按卡名限于Shotcut。

余项 · 隔离AX错误回执/真实动作效果原因，保留各场景unknown与不重放边界；三任务通过均不关闭，跨应用同机制尚未证实。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-92`。

[相关 · MEDIA-WRITE-02: Shotcut Open File AX action reported e…](../11/I_20261104_src-media-write-02-shotcut-open-action-unknown.md) · [同月目录](INDEX.md)
