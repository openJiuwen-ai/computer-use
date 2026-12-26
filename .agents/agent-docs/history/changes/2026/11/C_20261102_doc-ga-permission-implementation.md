---
topics: ["input-routing", "build-runtime"]
sources: ["cua-docs:ga-linux-permission-implementation.zh-CN.md"]
---

# [Linux] 统一管线与显式全局输入授权

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

旧 Linux hello 和 NativeBackend 以固定 exclusive 字符串表示完整输入许可；该字段不能表达默认未授权的第三档输入。现改为 hello globalInputAllowed 严格布尔值，原样绑定当前后端会话；删除 desktop mode 协议、构造及截图字段。AT-SPI 对象动作、文本 setter、原生 focus、窗口激活、现有 XTest 几何转换及成对释放均保留。

## 验证及边界

在 macOS 上通过当前 editable SDK 的独立 pytest 进程运行 Linux 的平台无关机制回归：

结果：281 passed。新增覆盖包括 hello 布尔值校验与会话 echo、未授权键盘／文本／粘贴在接收者准备前停止、未授权 click／scroll／drag 在曝光准备前停止、缺少许可时最终事件边界停止。现有无 XTest 的 focus、对象 action、输入语义、几何变化及释放回归保持通过。只对本来验证 XTest 事件的几何 fixture 显式授权，没有整体将测试默认改为授权。

原件涉及 具体问题与保留能力、条件的主体、路线与时点、状态与旧规则处置、验证与边界。

原件 `cua-docs:ga-linux-permission-implementation.zh-CN.md`。 内容摘要 `58c5300f0f2a1e7c`。

[同月目录](INDEX.md)
