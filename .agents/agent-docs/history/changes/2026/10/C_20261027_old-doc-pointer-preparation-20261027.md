---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/pointer-preparation-20261027.zh-CN.md", "document-revision:593dbc1877f97ede6d49063d718c351ee6c04fb9"]
---

# CONTROL-034：指针准备几何过期的定位、修复与实机复验

研发或验收记录。日期 2026-10-27 采用来源文件或批次日期。

本轮确认并修复了一个可稳定复现的根因：元素指针准备先保存屏幕点，窗口准备可能移动同一原窗口，内层却用旧点判断就绪；外层原本安排的几何刷新尚未执行，操作就已被拒绝。修复后通用旧失败用例通过，真实 Calc 原空 B5 也完成后台一次替换及同原元素 Return。没有放宽原目标／窗口边界，没有新增点击、激活重试或输入重放。

原始北京时间09:58（日志01:58 UTC）那次B5日志未记录终检点和几何，不能事后唯一认定其诱因。下述通用因果链已经实测；历史单次诱因的不确定性保留，不归因外部争用，也不把两次未复现当成修复证据。原失败原件仍见首次直接操作记录。

## 验证及边界

原回执只能说明“窗口激活已确认，随后指针未就绪”，无法区分前台丢失、物理点命中变化和明确的另一key窗口。新诊断保留同一次判定已经使用的前台PID、是否查询命中、命中来源／状态／窗口ID、窗口类别与焦点分类；未查询不伪装成无窗口。元素准备记录已经采集的mapping／frame／point。失败后的只读几何明确标为postFailure，不当作早先决策时点的证据。

诊断阶段原B5和新B8均正常替换、提交。公共按钮点击和单元格在外层激活时移动窗口也成功：按钮已有新版点击管线刷新；单元格的Capture发生在外层激活之后。这两组成功不证明旧的内层准备没有问题。为覆盖真正的故障边界，增加独立原生验收，保留一次解析的原AX对象，直接调用生产 NativeElementPointerUnit.prepare，成功后至多一次deliver；失败不继续派发。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/pointer-preparation-20261027.zh-CN.md`。 版本 `593dbc1877f97ede6d49063d718c351ee6c04fb9`。 内容摘要 `87c43ff812bf2bcd`。

[同月目录](INDEX.md)
