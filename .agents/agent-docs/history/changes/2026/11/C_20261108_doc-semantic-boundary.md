---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-049-native-numeric-ax/semantic-boundary.zh-CN.md"]
---

# 数值设定和文字替换的语义边界

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

目前公开 Element.type_text(text, replace=True) 接受 str，内部意图是 replace，请求仍携带原字面量。NativeReplacementUnit 要求控件自身的选区语义。Firefox 这只端口没有可读文本范围，却已有精确定向的 Select All、数字键、App/Element 粘贴对照。草稿数值探针用 type_text 的隔离入口验证可达性，属于实验调用合同。 公开接口 · 替换能力 · 真实草稿对照

Mozilla 给增量对象加入的 AXValue setter 保证的是这条原生数值能力。Gecko 主干中，HTML number 控件的 SetCurValue 调 SetValueAsNumber，数值转为非本地化的字符串后进入 ByContentAPI。SetUserInput 另走用户编辑分支并触发 input，失焦时是否触发 change 还依赖这一焦点周期是否存在用户修改。HTML 标准也将脚本设值、用户触发的 input、显式确认和步长校验分别定义。这是源码推论，安装版的具体可见效果仍由真实对照确认。

## 机制与选择

草稿 setter 实测通过后，可在独占 Worker02 的自有 Firefox 159.0.1 窗口中打开这份本地页面。固定实验签名 771d990／5c245e51…，使用 --no-allow-global-input。页面预设 Measured number=12，相邻 Neighbor number=42，禁止外部资源、网络请求和表单提交。页面本身会显示 DOM 数值、校验、信任事件计数、独立事件驱动模型和失焦快照。 离线 HTML 见证页

使用完全相同的文件、动态核对自有 PID 和窗口。每组用新页面和新的焦点周期。焦点设到 Measured number 后直接观察初态，确保 12、邻近 42、用户写事件均为零。键盘正对照使用原窗口 super+a 后定向按 3、4、5，实验对照仅对原控件调用一次 type_text("345", replace=True)，空对照不写入。每组以同一个非修改手段把焦点移到 Blur witness，可在已确认当前接收者时使用 scoped Tab。保留写后以及失焦后两次页面快照和原生回执。页面不模拟 input 或 change。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-049-native-numeric-ax/semantic-boundary.zh-CN.md`。 内容摘要 `95268366e11ba3ed`。

[同月目录](INDEX.md)
