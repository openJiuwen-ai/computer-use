---
topics: ["input-routing", "agent-integration", "build-runtime"]
sources: ["cua-docs:ga-adapter-permission-implementation.zh-CN.md"]
---

# MCP／参考客户端的输入授权与结果交付增量

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

原 MCP、Agent 配置和 Linux 启动器以 exclusive／COMPUTER_USE_DESKTOP 固定值代替输入许可。该值既无有效的模式选择，又使第三档输入缺少默认拒绝边界。本轮删除旧 CLI 参数、配置字段、环境变量读取、日志字段及文档示例；不保留旧值映射或弃用包装。

MCP 现在以 --allow-global-input 显式设置本次宿主会话；默认 false。权限通过 ComputerUseServer → ExecutionSession → worker argv → Computer(allow_global_input=...) 传入 SDK，日志记录 globalInputAllowed。重启 worker 仍使用原会话的显式值；不从父环境、当前焦点或 demo foreground 选项继承输入许可。Windows worker 启动仍保留现有进程 Job 约束、身份校验、超时及清理。

## 验证及边界

根任务实际运行 SearchInputProbe 时，输入效果断言均已通过，但最后记录结果因新 ActionResult.observation 中的 LazyObservation 不能由默认 JSON 编码器序列化而失败。这是手工验收调用方尚按旧的标量 receipt 形状保存结果，不是本次输入动作失败；原 finally 已执行清理。

增加测试辅助 tests/manual/artifact_json.py::encode_artifact，按 Mapping／公开 Observation 字段保存结构化文本、准备证据和图像 SHA256／字节长度／像素尺寸／格式；现有显式 PNG 文件保留，不往 JSON 复制截图字节。相关 report/result 出口迁移到该编码器；诊断原有 journal 格式不变。未知对象仍报类型错误，不用 default=str 隐藏新的合同变化。辅助器只读取已有观察，不重新观察、不改变输入状态或模型图像交付代际。

原件涉及 问题、保留与行为差异、条件归属、状态与次序、写后观察的验收记录调用方迁移、通用能力错误的旧模式命名清理。

原件 `cua-docs:ga-adapter-permission-implementation.zh-CN.md`。 内容摘要 `284ea80314dff614`。

[同月目录](INDEX.md)
