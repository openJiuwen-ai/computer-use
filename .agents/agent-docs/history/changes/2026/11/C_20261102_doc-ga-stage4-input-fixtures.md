---
topics: ["verification"]
sources: ["cua-docs:ga-stage4-input-fixtures.zh-CN.md"]
---

# 阶段 4：鼠标按钮／次数与剪贴板所有权验收夹具

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

日期：2026-11-02。最初准备阶段只新增独立验收夹具与 runner，不修改生产代码，也不修改已有 WriteOperationsProbe；该准备阶段没有启动界面、操作剪贴板或发送输入。随后由主任务顺序执行真实验收；由鼠标夹具发现的资格问题及局部生产修复，单独记录于定向接收者资格诊断。

新增 PointerButtonProbe.swift 与 pointer_button_workflow.py。

## 机制与选择

解决什么、保留什么： 本文补真实按钮／次数与剪贴板所有权竞争的验收缺口，复用现有 SDK、定向鼠标事件序列、正常粘贴和 ownership-aware 清理。指针最初发现的是坐标路线准入过严，修复与四问见独立诊断文档；剪贴板本次证明已有机制有效，未虚构新的生产修复。

检查属于谁： 鼠标准入只在原生被选定的 captured coordinate 路线内改变；夹具回调和 guard 是验收 oracle，不成为公共 SDK 的新门槛。剪贴板 owner generation／内容检查由原生剪贴板资源清理负责；fixture cleanup 是另外的测试资源管理，不影响 SDK 选路或业务状态。

## 验证及边界

2026-11-02，主任务用同一驱动 SHA256 9d64c377b61d47e9d564d62408677708da680e74cb9b2cb2a1cf8a648fc67b42 顺序执行两组完整链；两组均固定 allow_global_input=false，并记录实际源码 manifest。下面结论只覆盖这些具体机制与条件，未执行全局输入授权后的正例。

鼠标结果：pointer-buttons-fmv8hhwe/result.json，passed=true。

原件 `cua-docs:ga-stage4-input-fixtures.zh-CN.md`。 内容摘要 `6480ee415bc464db`。

[同月目录](INDEX.md)
