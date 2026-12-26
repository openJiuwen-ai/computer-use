---
topics: ["verification", "documentation"]
sources: ["cua-docs:jit-compilation/compile-general-desktop-validation-20261207.zh-CN.md"]
---

# Compile 在真实文档和跨应用任务中的验证

研发或验收记录。日期 2026-12-07 采用来源标明的日期。

2026-12-07，在 macOS 的 TextEdit 和 LibreOffice Calc 上做了 6 组冷启动配对实验。12 次对话中有 12 次同时满足文件验收和用户答复要求。四次有 TextEdit 方法可用的冷启动中，Agent 实际成功调用了 2 次。Calc 的两轮编译均耗尽 40 次模型调用，没有产出可被新会话发现的表格方法。在这组任务中，发布成功和方法调用成功都没有保证用户更快收到正确结果。

每一对实验使用同一模型、同一份初始文件和逐字相同的自然语言任务。每次用独立的参考 Agent 进程和 MCP 会话，模型仅从任务文字及正常工具说明中发现方法。空库对照也启用 Compile。下表用千 token（输入含缓存，加输出）和从请求到最终答复的秒数计量。每个条件各测一次，单项差值不能外推为普遍收益。

## 验证及边界

TextEdit 发布了 append_line_once(document: str, line: str) -> dict。调用方给出已打开的 UTF-8 文本绝对路径、一行新文字。初版编译消耗 1,547,258 token、177.2 秒，两个真实样本均通过。初版从渲染文本提取当次数字 ID，再调用 element(int(...))。ID 没有被持久化，但经验源码违反了使用具名控件路径的约定。发布时的静态检查只识别能求值为整数字面量的选择器，真实发布放过了这种写法。初版方法 · 发布时的选择器检查

给一个新 Agent 提供单窗口和长文档的失败证据后，它用 1,704,510 token、157.2 秒修订了同一个接口。新版通过 [{"role": "textArea", "identifier": "First Text View"}] 每次重新定位编辑区，跟随 read_text().next 读取所有页，四次草稿验证覆盖实际追加与重复调用。单窗口仍有 refs or [0] 的实现假设，返回值含两份全文。修订后的方法 · 修订版四次验证

原件涉及 冷启动实测、跨应用任务如何验收、打开应用后，当前 App 对象是否有经验方法、生成的接口与失败边界、工程判断与实测范围。

原件 `cua-docs:jit-compilation/compile-general-desktop-validation-20261207.zh-CN.md`。 内容摘要 `96079a54b51360e2`。

[同月目录](INDEX.md)
