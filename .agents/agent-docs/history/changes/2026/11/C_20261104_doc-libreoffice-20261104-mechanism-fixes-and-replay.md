---
topics: ["project-evolution"]
sources: ["cua-docs:libreoffice-20261104-mechanism-fixes-and-replay.zh-CN.md"]
---

# LibreOffice 真实复现、机制修复与操作链复验

研发或验收记录。日期 2026-11-04 采用来源标明的日期。

日期：2026-11-04。承接 14:27 DeepAgent 运行复盘。本轮在隔离工作树 computer-use-libreoffice-mechanism、分支 codex/libreoffice-mechanism-20261104 实现，基线为 f79dde16c31f63689a3c425a9cc6a78b880160c5。对象为真实 LibreOffice [网络地址]，不以 Qt/AppKit 测试替代实机验收。

原 DeepAgent 的 sort 最近文档元素存在、身份和窗口归属有效，但不提供 AX action。SDK 在后台允许几何候选，置前后却要求 AX 命中结果必须证明目标；LibreOffice 的应用级、系统级命中查询都返回 -25208（notImplemented），于是置前反而使全部路线失去资格。

## 机制与选择

同一真实窗口的坐标点击经 CGEvent.postToPid 完成派发，但没有打开条目；物理鼠标路线能打开。当前安装版本对应的 LibreOffice 源码 中，sendMouseEventToFrame 用 NSEvent.mouseLocation 重新计算接收窗口和业务坐标。这解释了为何仅投送携带坐标的合成事件不能保证同等效果。

## 验证及边界

Python 全量单元测试：1345 passed，1 skipped。涵盖名称规范化、关闭弹窗后的 App 查询恢复、固定身份与未交付观察边界、AX 失去正文后的实际 MCP 图片交付，以及原有架构检查。

原生机制验证通过七组：NativeWriteStage、NativeElementPointerContinuity、NativeForegroundRestoration、NativeFocusComposition、NativeUnifiedPointerPolicy、NativeInputActivity、NativeCapturedPointerSequence。最后的前台范围和完整派发回执改动分别重跑受影响组；工作树及主目录完整构建通过。没有将局部测试通过扩大成 GA 结论。

原件 `cua-docs:libreoffice-20261104-mechanism-fixes-and-replay.zh-CN.md`。 内容摘要 `8de8ad98c826ab33`。

[同月目录](INDEX.md)
