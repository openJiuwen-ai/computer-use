---
topics: ["verification"]
sources: ["cua-docs:evidence/intent-execution-8ca5-20261126/input-reliability-20261127/real-apps/README.md"]
---

# [macOS] macOS 真实编辑器与工作表验收

研发或验收记录。日期 2026-11-26 采用来源文件或批次日期。

从待验 computer-use 仓库根目录运行。每个进程打印新建的证据目录，里面有当前驱动指纹、各次公开调用的回执、独立终态和保护窗口的编辑计数。用独占的交互桌面执行，两份用例会短暂打开本地测试窗口并将测试用 AppKit 文本编辑器置于前台。

Calc 创建独立 LibreOffice 用户目录和临时 FODS。B2 初值为 CUACOBALT，A1、B1 存有不同保护值。首次截图由 Vision 定位 B2 文字，紧接着调用一次窗口定向坐标点击、一次窗口输入和一次 Return。保存后，直接从 FODS 的表格 XML 读取 A1、B1、B2。额外的保存只用于观察结果。普通路线必须实际完成；强制指针路线还单列一种结果：当前真实鼠标语义无法送达目标且 SDK 在派发前拒绝时，验证只有一次点击调用，工作表没有写入，保护编辑器零修改。

原件 `cua-docs:evidence/intent-execution-8ca5-20261126/input-reliability-20261127/real-apps/README.md`。 内容摘要 `a3bd99007dfbad00`。

[同月目录](INDEX.md)
