---
topics: ["input-routing"]
relations:
  verifies: ["I_20261208_cua-0490"]
sources: ["cua_issues:issues/CUA-0490/verification.md"]
---

# [macOS] 金额控件的子编辑器在准备前被判不能输入，聚焦原字段后可写 · 复验

CUA-0490 的复验。编目日期 2026-12-08 采用来源登记日期。

2026-12-08（北京时间）

固定候选 b83b93a8004f31a0003a3ab38c38f8f404d5bbbb，正式任务 #15 的全新 OS-Omni 15.2 客体初态。通过同一 UI 的 Transfers 页选择空 Amount。基线和候选独立初始化。原始批次使用 49d06e27；本次故障对照使用含最新公共 develop 的 1f9dca6c。

原字段为可聚焦且选中文字可写的 AXTextField。内部 AXIncrementor 及其两个箭头的焦点、选中文字、数值均不可写。原解析把调节器视作文本编辑边界，原调用在零派发时失败。基线点击原栏后定向打字则将 38.40 写回同一个 AXTextField。

来源 `cua_issues:issues/CUA-0490/verification.md`。

[复验对象 · \[macOS\] 金额控件的子编辑器在准备前被判不能输入，聚焦原字段后可写](I_20261208_cua-0490.md) · [同月目录](INDEX.md)
