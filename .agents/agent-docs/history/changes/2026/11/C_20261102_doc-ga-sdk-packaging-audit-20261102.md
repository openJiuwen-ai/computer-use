---
topics: ["build-runtime"]
sources: ["cua-docs:ga-sdk-packaging-audit-20261102.zh-CN.md"]
---

# SDK 独立包装与导入检查

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

2026-11-02。主方案阶段 5 的局部检查，不构成 GA 或原生安装完成声明。检查对象是当时工作区的隔离快照；后续生产源码仍有修改，最终交付需对稳定版本重做对应验收。首轮检查未改生产代码；随后按根代理指令完成下述三项包装／指引收口。全程未构建或运行原生驱动、未操作 UI。

现有 setup.py 把 SDK、MCP、参考 Agent 与构建工具映射成独立 Python 包，并随 wheel 附带原生构建输入。此机制保留即可，不需要新包装框架。wheel 安装后，computer_use.paths.repository_root() 将资源按 manifest hash 物化到用户可写目录，避免向 site-packages 写入构建产物。

## 验证及边界

原生驱动仍应由根代理统一构建，避免和正在进行的源码／构建竞争。本次没有新建发布治理系统，也不要求重复全部桌面样本。

最终版本应执行一次新的隔离 sdist/wheel 构建，普通安装时使用声明的依赖；从非仓库目录启动 SDK，记录实际模块路径。然后在与正常用户安装一致的资源目录运行 computer-use-build、computer-use-permissions，使用当前协议完成独立 SDK 启动及一条已定义的受控完整链。确认无需 MCP 服务、Agent 或模型即可观察和执行；默认不得授予全局输入。若权限需要系统授权，明确保留为授权步骤，不通过复制旧驱动冒充安装成功。

原件涉及 已有能力与实际证据、发现的收口项、稳定版本的后续验收、三项局部收口已实现。

原件 `cua-docs:ga-sdk-packaging-audit-20261102.zh-CN.md`。 内容摘要 `6e70cbe952a7a082`。

[同月目录](INDEX.md)
