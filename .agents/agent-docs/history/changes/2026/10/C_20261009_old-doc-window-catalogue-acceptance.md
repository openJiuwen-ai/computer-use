---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/window-catalogue-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 窗口存在性查询一致性（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

在 OSWorld 第 1 题的新原始副本上运行 ReAct，GIMP 的“打开位置”对话框可以观察和截图，但点击、文字输入及 Escape 都被拒绝：foreground target window disappeared or changed owner。21 次工具调用后停止重复尝试；没有生成输出，不能算通过。完整轨迹保存在 .artifacts/osworld-assist-20260927/gimp-fresh/react/。

## 机制与选择

直接查询同一个原生窗口确认：CGWindowListCopyWindowInfo(.optionIncludingWindow, id) 返回空数组，但 .optionAll 返回相同编号、原进程 PID、标题与矩形。它并未消失。旧截图校验已经处理这类缺失，后加入的前台准备和 popup 层级查询却各自直接使用单窗口查询，导致观察与操作对同一对象得出矛盾结论。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/window-catalogue-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `6121cc1af45d9e21`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/window-catalogue-acceptance.zh-CN.md)

[同月目录](INDEX.md)
