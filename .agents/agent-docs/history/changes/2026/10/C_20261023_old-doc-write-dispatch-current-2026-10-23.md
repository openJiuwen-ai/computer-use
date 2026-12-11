---
topics: ["action-receipts", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/control/write-dispatch-current-windows-2026-10-23.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# [Windows] 当前项目 Windows 与公共 Python 写入派发机制

研发或验收记录。日期 2026-10-23 采用来源文件或批次日期。

返回跨项目对照与优化建议

研究日期：2026-10-23。

## 验证及边界

NativePointer.Plan预先按两端生成24等分move（起点加24点），每个规划点先检查属于captured display canvas且落在真实显示器（NativePointer.cs:93-97）；不是边拖边发现越界。目标是原capture固定坐标轨迹，绝不在中途按新的窗口位置重算终点。

dispatch初始RequireIdle+Guard后一批[move(start), leftDown]（NativePointer.cs:284-288）；随后每一段先Wait(12ms)，然后Guard该段点（:289-293），再发送一次move；正常轨迹最少24×12ms=288ms，加校验/系统调用耗时。没有另加长按或起拖阈值等待，不应凭这点断言某应用会失败。

原件 `cua-programmatic-toolkit:docs/research/control/write-dispatch-current-windows-2026-10-23.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `326c604cfbb4969a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/research/control/write-dispatch-current-windows-2026-10-23.zh-CN.md)

[同月目录](INDEX.md)
