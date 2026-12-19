---
topics: ["project-evolution"]
relations:
  follows: ["I_20261208_0153_cua-0417-d15-005-freecad-path-package-dependency"]
sources: ["cua_issues:issues/CUA-0417/issue.md#L52"]
---

# [macOS] FreeCAD 0.21.2 的 Path 随包 NumPy 无法加载 · 调查与处置补记

原卡 `CUA-0417` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 本轮结论

按原卡更新日编目，段落未给出独立日期。

应用自带 Python 导入 NumPy 时，系统加载器拒绝随包的重复 LC_RPATH，发生在 Path 工作台建立前。待验证可加载同类型工作台的正式发布包后再调度。保留该题初态阻塞。 本卡按 应用发布包 结案。 归因与原件索引

原件 `cua_issues:issues/CUA-0417/issue.md#L52`。

[原记录 · \[macOS\] FreeCAD 0.21.2 的 Path 随包 NumPy 无法加载](I_20261208_0153_cua-0417-d15-005-freecad-path-package-dependency.md) · [同月目录](INDEX.md)
