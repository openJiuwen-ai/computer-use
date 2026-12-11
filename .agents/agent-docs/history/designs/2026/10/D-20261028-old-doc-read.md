---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/design/read.md@75c4faf727eb", "document-revision:75c4faf727ebe7422f16af486633af6e41ba4369"]
---

# v6 读取与无障碍展示

设计或调查。日期 2026-10-28 采用Git 提交日期。

驱动通过 nativeRawNodeMetadata 声明额外采集字段。默认节点读取按平台追加下表字段，保留系统名称、数值和字段失败状态；显式指定 fields 的查询只读取指定字段。

macOS · AXPosition: {x,y}、AXSize: {width,height} · AXMinValue、AXMaxValue、AXValueIncrement、AXValueDescription

## 验证及边界

SDK 的 state.text 是本次有界主树；同次额外原生事实经 state.readDetails() 查看，需要元素当前状态时使用 Element.read()。MCP 的 full／diff／unchanged 依据模型已收到的历史。动作不自动读树，需要新状态时显式 read()。

窗口截图由调用方显式显示。图片元数据保存所属窗口、尺寸与坐标空间；窗口图、桌面图、上下文缩略总览不能互换坐标。截图可用也不自动证明该模式下存在可执行的视觉输入路线。

原件涉及 原生图与公共语义索引、窗口像素与 AX 的时间边界、1. 流水线与职责、2. 选择范围与采集、原始节点元数据、3. 语义组织与压缩。

原件 `cua-programmatic-toolkit:docs/design/read.md@75c4faf727eb`。 版本 `75c4faf727ebe7422f16af486633af6e41ba4369`。 内容摘要 `600327a47b620a5f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/75c4faf727ebe7422f16af486633af6e41ba4369/docs/design/read.md)

[同月目录](INDEX.md)
