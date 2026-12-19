---
topics: ["agent-integration"]
sources: ["cua-docs:decisions/decisions-routing-investigation-20261202.zh-CN.md"]
---

# Calc 与 GIMP 执行失败复盘

设计或调查。日期 2026-12-02 采用来源文件或批次日期。

Calc 保存 D2 后输入 D3 · D3 和所属表格报告焦点，应用级焦点仍指向无角色、父对象和窗口的已禁用代理。原驱动拒绝键入，指针准备使选区移到了 T21。三条路线均未派发所请求的文字。 · 共享 SDK 的接收者误拒绝，同时有错误的准备副作用。保留原窗口、进程和单元格身份，交叉验证失效代理与原单元格的独立焦点。指针准备复用网格输入对真实鼠标位置的约束。

Calc 对空单元格直接 replace · 原驱动把没有文本选区当作缺少完整替换手段，即使当前值与字符数都明确为空。 · 空编辑缓冲确证后可在同一调用内选中确切单元格，再在首个按键前重新验证。已有内容、测量失败或另一个真实接收者不会获得空值替换资格。

## 机制与选择

调查基线为个人 decisions 分支的 4c7490a5。在 macOS 上使用继承父进程权限的开发驱动，所有实机操作均关闭全局输入。测试使用新建的工作簿、PNG 和独立应用实例。普通 SDK 探针和真实 DeepSeek Flash 的单次委托分别核验。

原件 `cua-docs:decisions/decisions-routing-investigation-20261202.zh-CN.md`。 内容摘要 `391d46f894bb2125`。

[同月目录](INDEX.md)
