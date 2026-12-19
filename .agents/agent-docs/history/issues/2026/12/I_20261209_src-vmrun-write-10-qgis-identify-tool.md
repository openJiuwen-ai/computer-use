---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-10-qgis-identify-tool.md"]
---

# VMRUN-WRITE-10 — QGIS Identify AX selection versus canvas tool

原始问题快照 `VMRUN-WRITE-10-qgis-identify-tool`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并完成合法初态的原操作复验；exclusive 强物理证据范围已验收，历史旧采样未知仍保留。

D16-039 / development-57，Terra，QGIS 4.2.3，6ed。021新观察64 Identify Features未选、47 Pan Map选中。022唯一element64.click dispatched，随后同批map click(530,245)；后树64选中/47未选，但画布已移动且状态栏Pan distance17.515km。023又一次map click(570,230)后仍Pan distance3.897km。024独立toolbar坐标(982,50)后，025/026实际像元Identify才产生0.5/0。


## 定位或复核

8137d9cf / 593b887c 的 RP-QGIS-01 中，先证当前画布为 Pan，再对原 Identify 元素一次 click()；随后独立地图查询真实出现 ndvi / Band 1 = 0。同查询原元素 exact-hit、WindowServer770、foreground PID12119、focus.target 产生 readyPhysical，唯一 execute400 实际只派发 move/down/up 三个 HID 事件，无 AXPress、准备输入或重放，cleanup 完整。

协调者已核两份完整 raw SHA、26 条原始摘录、真实事件与业务图／应用计数，见独立核验及最终报告。仅验收已定义的普通前台标准窗口强证据策略；历史旧采样未补造，Krita、Fiji、shared 和 unknown 分支仍各自追踪。原任务失败／补救记录不覆盖，未将此操作复验冒作整个原任务重跑。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-10-qgis-identify-tool.md`。

[同月目录](INDEX.md)
