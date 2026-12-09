---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/RP-MODEL-01-experience-directory-read.md"]
---

# RP-MODEL-01：经验目录不存在时，模型的只读预检脚本直接迭代目录

原始问题快照 `RP-MODEL-01-experience-directory-read`。日期 2026-10-30 采用原件引用的最早有日期批次。

## 来源所载现象

当前记录：模型脚本错误，已纠正后续分支，最终处置交 root 审阅；不归为 SDK 输入或包完整性失败。

RP-QGIS-01 client002 中，修复者已完整核验权威 manifest、源8137d9cf和全部3104文件无差异。随后检查 experience README 不存在时，代码直接对 [本机路径] 调用 iterdir()，该根目录也不存在，触发 FileNotFoundError。技能约定不存在/空目录表示没有已安装经验包；应先判断根目录是否存在。


来源 `cua_issues:historical/source-records/cua-dataset/RP-MODEL-01-experience-directory-read.md`。

[同月目录](INDEX.md)
