---
topics: ["target-binding", "window-observation", "documentation"]
relations:
  follows: ["I_20261019_cua-0017"]
sources: ["cua_issues:windows/issues/CUA-0017/issue.md#L32"]
---

# [Windows] 首次读取可见 Chromium 正文只取得失效占位文档，未取得实际编辑器 · 调查与处置补记

原卡 `CUA-0017` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 验收与状态

原段落标明的日期。

状态历史：测试端发现并以原生只读对照定位，优化端选定初始化边界并实现 C10；冻结后同会话复核，三个有根新进程的首次读取／编辑链、22项版本可核验的原生读取及1720项全量回归完成，verifying → closed / fixed。另一个目录超时样本单独保留，未以补充成功覆盖原失败。

原件 `cua_issues:windows/issues/CUA-0017/issue.md#L32`。

[原记录 · \[Windows\] 首次读取可见 Chromium 正文只取得失效占位文档，未取得实际编辑器](I_20261019_cua-0017.md) · [同月目录](INDEX.md)
