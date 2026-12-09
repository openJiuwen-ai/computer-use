---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/design/native-ownership.md", "document-revision:4f26870280ff868a0731fa25ff46c1d9bdd0d2a5"]
---

# v5 状态与原生资源归属

设计或调查。日期 2026-10-23 采用Git 提交日期。

读取与执行分成两条流水线，但共享同一套身份和事实。公共 Python 决定范围、语义、组合关系和执行路线；原生驱动持有系统对象、执行有限单元并做最后检查。完整定义见执行 SDD，旧结构见历史说明。

NativeController / AppState · 已选工作根、当前观察范围、原生引用映射、已捕获文本与图片 · 不以最新前台或同名窗口替换旧工作根

## 验证及边界

begin 固定意图并取得 operation；inspect 返回当前事实和已绑定合同；execute 只能使用该 operation 的有效合同；finish 释放本次输入与协调资源。请求去重、operation 内步骤去重、对象生命周期分别负责不同边界，不能互相替代。

准备可能创建或改变内部 editor。因此解析依赖与输入接收者需在派发前重新核验；原生可重读 Python 指定的依赖，不能另做一遍高层“猜哪个控件”的策略。取消、部分派发、清理失败的处理见请求期限。

原件涉及 Python 状态、平台状态、操作边界。

原件 `cua-programmatic-toolkit:docs/design/native-ownership.md`。 版本 `4f26870280ff868a0731fa25ff46c1d9bdd0d2a5`。 内容摘要 `00384b1ca18d20f8`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/4f26870280ff868a0731fa25ff46c1d9bdd0d2a5/docs/design/native-ownership.md)

[同月目录](INDEX.md)
