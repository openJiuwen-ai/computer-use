---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-POINTER-01-chrome-settings-geometry-refusal.md"]
---

# VMRUN-POINTER-01 — Chrome 设置按钮首次元素点击在派发前几何拒绝

原始问题快照 `VMRUN-POINTER-01-chrome-settings-geometry-refusal`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

首次 Downloads tree（019）和 both（020）均正常，原按钮为 295 button Change，上下文 294 Location [本机路径]，截图已实际查看。021 对已观察原按钮只调用一次 element.click()，返回 element pointer geometry changed during the sequence，effect none。后续同批 read 未执行；022 只读确认无选择器，路径及开关不变。没有模型重放、坐标补救或 AXPress 换路；没有 chooser，Cancel 未执行。

完整封存 raw：runs/2026-10-30-macos-vm-repair-downloads-projection-410-01/project-logs/2026-10-30T06-40-35-221Z-dd1c568a-8db6-4a9a-9716-61ba3cceac99.jsonl，47,831,083 字节，SHA256 7e20ff6a7cfc70460aac4145894e76a9d611d006ed6970eee3ab8da02dfc3f77。


## 定位或复核

正式作业 CHROME-CHANGE-BUTTON-LABEL-VERIFY-01 完成；现场source23304／driver12fc6c／manifestfca1abc7／3135 files及16flags均与批准包匹配。008对fresh真Change271仅一次公开click、一次execute318／step1，保持原targett309。

随后仅一组同点HID move／down／up，effectCount3、pendingEffects空、cleanup complete，route macos.hid.v1。009独立both与实际查看PNG确认本次新modal目录选择器Window3(parent0)出现；010仅Cancel411一次；011fresh both及PNG确认选择器消失、Downloads路径和Ask off／Show on未变。无第二Change、坐标／AXPress补救、目录选择或设置提交。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-POINTER-01-chrome-settings-geometry-refusal.md`。

[同月目录](INDEX.md)
