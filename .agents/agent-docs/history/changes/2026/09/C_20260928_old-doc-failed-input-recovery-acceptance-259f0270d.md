---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/failed-input-recovery-acceptance.zh-CN.md", "document-revision:d40c04cc702e5c0513415b937400e180f3db6812"]
---

# 失败输入后的原生点击恢复

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

邮件任务中，指定主题输入框时被置顶窗口挡住，准备未完成；后端保留了该元素作为 expected 键盘目标，阻止后续输入误投到仍有焦点的收件人框。这项保护正确，但模型随后成功点击另一个原生按钮，App 按键仍受旧失败目标限制。

普通 AppKit 双窗口夹具复现了同一问题：目标字段可输入，另一字段明确拒绝 AX 聚焦；失败后点击一个普通按钮，再对 App 按下 Command+A，旧版仍报 keyboard input target changed。失败发生在成功点击之后，不涉及邮件、HTML 编辑器或应用特判。

## 验证及边界

macOS 26.5.2／Apple Silicon 独立虚拟机、Node.js 22.18.0，显式配置 shared 与 COMPUTER_USE_FOREGROUND_ASSIST=1。操作通过项目 SDK；真实 AppKit 控件回调独立记录值，另核对 AX 选区及桌面采样。

旧版在第三条保护检查后、恢复快捷键处失败；修复后全部通过：

原件 `cua-programmatic-toolkit:docs/failed-input-recovery-acceptance.zh-CN.md`。 版本 `d40c04cc702e5c0513415b937400e180f3db6812`。 内容摘要 `fb14b89b820ae606`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/d40c04cc702e5c0513415b937400e180f3db6812/docs/failed-input-recovery-acceptance.zh-CN.md)

[同月目录](INDEX.md)
