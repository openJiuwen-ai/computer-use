---
topics: ["build-runtime"]
sources: ["cua-programmatic-toolkit:docs/app-experience-packages.zh-CN.md", "document-revision:c084f30f5baf55dfddba067566edcb53c3477d49"]
---

# 第一阶段：按应用发现并使用经验包

研发或验收记录。日期 2026-09-23 采用Git 提交日期。

状态：第一阶段已实现。更新日期：2026-09-22。提供可配置用户包目录、运行时 libraryRoot、Skill 发现规则和一个手写计算器示例包。默认只读取和使用；可选的生成阶段另见经验生成接入。实际验证范围见验收记录。

目标是让 Agent 先按目标应用找到包，再像阅读普通代码库一样，通过 README、入口文件和函数注释找到可用能力，使用现有动态 import 执行。MCP 仍只有一个 computer_use 工具，不新增库管理或经验执行工具。

## 机制与选择

在 MCP 服务进程上配置 COMPUTER_USE_PACKAGES_DIR，未设置或为空时使用执行该 MCP 进程的用户主目录下 .computer-use/packages/。Windows 同样按该用户主目录解析，不使用 macOS 固定路径。

配置采用本机文件系统路径，要求绝对路径；允许开头的 ~/ 按 MCP 主机用户主目录展开。不接受依赖当前工作目录的相对路径，不解释其他环境变量表达式。配置错误应明确报告，不静默回退到另一个包目录。

## 验证及边界

手写短索引和一个示例应用包，包含 README、入口与函数注释；按普通用户包安装到配置目录。

在 Node/MCP 上层解析 COMPUTER_USE_PACKAGES_DIR 与默认目录，暴露 libraryRoot；包与程序分别部署，不修改 Swift 或底层通信协议。

原件 `cua-programmatic-toolkit:docs/app-experience-packages.zh-CN.md`。 版本 `c084f30f5baf55dfddba067566edcb53c3477d49`。 内容摘要 `02687f2a13bfa78c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c084f30f5baf55dfddba067566edcb53c3477d49/docs/app-experience-packages.zh-CN.md)

[同月目录](INDEX.md)
