---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D03-050-bad-fixture-alias.md"]
---

# TASK-CONTRACT-D03-050: invalid PDF 文件别名不一致

原始问题快照 `TASK-CONTRACT-D03-050-bad-fixture-alias`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：root 已定界同一 supplied bad fixture 的别名映射；不改冻结合同/输入，执行效果仍待真实 Acrobat 验收。

Canonical instruction/fixtures/setup/verification/reference 使用 fixtures/broken.pdf；仅criterion0/materials写D03-050-broken.pdf。development-72 保留原路径和原bytes，sha256 de2671d807d992bb4f34ea2c53561e8daed9ad2ce20b0c277e50ec2346253733。按同一原invalid输入理解；不可用pypdf拒绝代替Acrobat实际不能打开提示，不减弱healthy copy第30页及重开要求。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D03-050-bad-fixture-alias.md`。

[同月目录](INDEX.md)
