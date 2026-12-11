---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-APP-03-freecad-qt-accessibility-dealloc-crash.md"]
---

# VMRUN-APP-03：FreeCAD 建体与 OBJ 导入时 Qt AX 对象释放崩溃

原始问题快照 `VMRUN-APP-03-freecad-qt-accessibility-dealloc-crash`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已评估遗留（类别2，版本限定，未修复）。FreeCAD 1.1.4 / Qt6.8.3 的 AX 对象释放崩溃已多次确证；内容观察与崩溃的精确因果仍未知。受控 Computer-only 视觉路线一次创建 Cube 并持续存活，可作为该操作的绕过。root 已审核有限 A/B、完整 raw 审计及实际 Cube 图；原任务评分保持不变。

H27 D15-003 的 Cube .click() 和重启后 Primitive 的 Down/Return，以及 H28 D15-009 的 Alias Mesh 模块 Open 确认，分别对应三个独立 FreeCAD PID 33679 / 33715 / 33833。三份 ips 均确认 macOS 26.5.2 arm64 未翻译、主线程 EXC_BAD_ACCESS/SIGSEGV，objc_release → NSArray dealloc → QMacAccessibilityElement dealloc +60，共同 Cocoa 插件 UUID a7991c5e-795e-3ddb-90f1…


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-APP-03-freecad-qt-accessibility-dealloc-crash.md`。

[同月目录](INDEX.md)
