---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CURA-STATE-01-modal-revalidation-after-dialog-close.md"]
---

# CURA-STATE-01 — 文件弹窗关闭后的旧modal复核拒绝

原始问题快照 `CURA-STATE-01-modal-revalidation-after-dialog-close`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

已更正017/019其实为App坐标而非键盘；原Main有效但begin阶段旧modal无法复核、零execute。040/042则是准备不可用，不是modal拒绝。当前83两范围绿，82未核。


## 定位或复核

状态：部分当前首效已验证。D15-053/development83 的017/019原Main坐标范围当前已覆盖；旧68e的具体modal提示寿命原因未知，D15-051/development82的043–050未据此关闭。040/042及P4为独立已验坐标子范围。

D15-053/development83/Cura5.13/68e，017/019在文件选择器关闭后App输入遭modal revalidation拒绝；020 reset与025重新读取后恢复。040/042关闭设置坐标亦被拒绝，043元素关闭恢复。D15-051/development82报告043–050旧modal复核→reset后恢复。这里只记录原回执与补救，不把reset后成功证明第一调用已成功。


来源 `cua_issues:historical/source-records/cua-dataset/CURA-STATE-01-modal-revalidation-after-dialog-close.md`。

[同月目录](INDEX.md)
