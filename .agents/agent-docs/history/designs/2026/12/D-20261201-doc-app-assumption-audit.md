---
topics: ["target-binding", "input-routing"]
sources: ["computer-use:docs/design/app-assumption-audit.zh-CN.md", "document-revision:acd3866dcc79068d61006f1ffe2e5d57bf4bfb2c"]
---

# 应用特判与输入接收者审计

设计或调查。日期 2026-12-01 采用Git 提交日期。

审计以 476be22c 为基线。检查范围包括公共 SDK、平台驱动、读取投影、Agent、MCP、分发和验收夹具。查找既包括应用名、进程名、构建号和二进制指纹，也包括组合条件，例如要求额外兄弟恰好有两个、控件标识符共享前缀、窗口标题曾被当作应用名。判定标准是，把不相关的事实改变后，同一控件是否仍然有能力接收同一项操作。

定向输入跨应用或跨窗口 · Windows 复用与应用名相同的窗标题。Linux 允许不同进程的同标题同矩形窗口共用 AX 根。macOS 选看起来最像主窗的 AX 根 · 应用与窗口使用各自的身份。X11 先核实资源归属。macOS 使用原窗口声明、弹层所有者与原控件发布关系。在同一物理窗上可以同时保留多个 AX 入口。Windows 标题回归 · X11 所有者回归 · macOS 弹层回归

## 机制与选择

坐标落进别的控件 · Calc 的名称、构建、哈希和后缀。Qt 标识符的层级和顺序。Chrome 标签的固定边距。拖放终点覆盖层的角色和树深 · 表格选择验证原格和原表。下拉选择核实已打开的原列表确实发布目标行。拖放发现竞争者后检查其他暴露点，完全遮挡时在按下前结束。原生 Views 标签组只在已知拖动层的真实鼠标命中机制下使用原件中心。表格回归 · Qt 回归 · 拖放实机夹具 · 标签组接收者

原件 `computer-use:docs/design/app-assumption-audit.zh-CN.md`。 版本 `acd3866dcc79068d61006f1ffe2e5d57bf4bfb2c`。 内容摘要 `fe3058c7468f8256`。

[同月目录](INDEX.md)
