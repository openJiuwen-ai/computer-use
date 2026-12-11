---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/api/agent.md@3e4aec36b64c", "document-revision:3e4aec36b64cfc16a0e1e8b7e839c9511ade43ec"]
---

# Agent Python API · v6

研发或验收记录。日期 2026-10-31 采用Git 提交日期。

Computer 是当前连接的桌面会话。app(name) 只创建句柄，首次 read 可启动未运行的应用。listApps() 返回应用入口或已发现工作实例的整数 id。macOS 列表每次枚举安装和运行应用，选中应用后由首次 read() 发现窗口；多个独立工作实例返回不同候选，使用 computer.app(id) 明确选择。

桌面图像观察也直接打印可用的 computer.app(id)，与 listApps() 共用引用目录，不要求再扫描应用列表。首次读取仍会解析独立工作窗口；存在歧义时返回候选，不擅自选择。

## 验证及边界

这次 API 变化只修改公共 Python 层，未改 Swift／C#／AT-SPI 驱动及 v5 wire protocol。平台能力不足时明确降级，不用新原生参数伪造能力。Windows／Linux 的公共接口和协议测试不能替代真实桌面验收。测试与实现状态见 v6 记录。

原件涉及 类型与签名、身份与作用范围、观察、图像与分页、输入语义、实现边界与验证。

原件 `cua-programmatic-toolkit:docs/api/agent.md@3e4aec36b64c`。 版本 `3e4aec36b64cfc16a0e1e8b7e839c9511ade43ec`。 内容摘要 `1ba8502759b2b8f2`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/3e4aec36b64cfc16a0e1e8b7e839c9511ade43ec/docs/api/agent.md)

[同月目录](INDEX.md)
