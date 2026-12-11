---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/query-context-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 模态关闭后的查询上下文

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

此前 TextEdit ReAct 完整任务的第 25 步，app.window("10") 取回了缓存中的打开面板 App。它的固定工作根仍为窗口 10，但先前 read() 跟随 Go To sheet 后留下的查询根仍为子窗 scope12。子窗已经关闭，打开面板 10／scope11 仍在。查询进入错误 surface，因此被原生 begin 拒绝，effect=none。该调用并没有证明面板 10 已关闭。

这属于公共查询上下文问题。window(ref) 复用同一 App 身份本身没有问题；丢弃整个缓存、放宽原生失效校验或把旧 Element 改绑父窗都不是合适修复。原始证据见附属窗口回归报告，轨迹位于 .artifacts/react-backend-comparison-20261016/run-074053/01-textedit_document-project/。

## 机制与选择

复用既有 App 键盘上下文协调，将 window_context.py 的公共层内部函数统一为 app_context：

查询来自最后一次窗口观察时，先核对原 App 的窗口目录。工作根仍存活、原模态及离开的中间子窗确已消失、父链已确认，才能回到同一范围内先前观察过的祖先。

## 验证及边界

tools/archive/v5/acceptance/v5-native-query-context.py 使用普通 AppKit 窗口和 sheet。读取弹窗后，通过公开 Element 点击关闭；不调用 App.read 刷新父窗，直接复用此前创建的查询和新查询，核对真实按钮回调。

通过结果：.artifacts/v5-native-query-context-20261016T080025-798968/report.json。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/query-context-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `6eee57fe965bda86`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/read/query-context-20261016.zh-CN.md)

[同月目录](INDEX.md)
