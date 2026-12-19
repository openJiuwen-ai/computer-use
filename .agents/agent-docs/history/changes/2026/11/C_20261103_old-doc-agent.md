---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/api/agent.md", "document-revision:e0f8288f4141f7ab085f08393087673056a1e19a"]
---

# Agent Python API · v6

研发或验收记录。日期 2026-11-03 采用Git 提交日期。

Computer 是当前连接的桌面会话。app(name) 只创建句柄，首次 read 可启动未运行的应用。listApps() 返回整数 id；同应用的独立工作窗口作为不同候选，名称有歧义时显式选择 computer.app(id)。

macOS 的应用字符串也接受目标电脑上的绝对 .app 路径，包括标准安装目录之外的合法应用包。首次读取只查询该路径及其运行实例，由驱动解析符号链接并保留原安装文件身份，再经过正常启动流程；同路径多个运行实例仍需显式选择。相对路径不扩展为安装路径，旧驱动未声明精确路径发现能力时保持原目录选择范围。

## 验证及边界

这次 API 变化只修改公共 Python 层，未改 Swift／C#／AT-SPI 驱动及 v5 wire protocol。平台能力不足时明确降级，不用新原生参数伪造能力。Windows／Linux 的公共接口和协议测试不能替代真实桌面验收。测试与实现状态见 v6 记录。

原件涉及 类型与签名、身份与作用范围、观察、图像与分页、输入语义、实现边界与验证。

原件 `cua-programmatic-toolkit:docs/api/agent.md`。 版本 `e0f8288f4141f7ab085f08393087673056a1e19a`。 内容摘要 `a4a449f226afcd39`。

[同月目录](INDEX.md)
