---
topics: ["window-observation", "verification"]
sources: ["cua-docs:evidence/sdk-rust-packaging-20261110/windows-x64-integrated-8fda82a3/README.md"]
---

# [Windows] Windows x64 固定候选 8fda82a3 验收状态

研发或验收记录。日期 2026-11-10 采用来源标明的日期。

固定树 8fda82a35ca1df56452c3569d38e4e58f721bef2，源码归档 SHA-256 为 a93184b141398286cdfc37d29eeb8b38ed09f5b20a285904519ad66ba2369c00。Windows 驱动源码树 99fe23df5c07fa6c6ba913c7ac274ad7bebe4707 与冻结基线一致。Windows 驱动、MCP 和参考 Agent 均无源码差异。 固定树 · 源码校验 · 保护路径对照

2026-11-10 23:24（上海时间）对已配置别名 computer-use-windows 重试。TCP 22 建连，客户端发出版本字符串，随后远端关闭连接。远端版本字符串、密钥交换、身份验证和只读 ver 都未到达。主机、服务和密钥配置均未修改。 握手阶段

## 验证及边界

需要原已授权主机恢复访问，或一台现成的 Windows x64 测试桌面。源码构建需要 Rust 1.85.1 的 MSVC 工具链、Visual Studio Build Tools 与 Windows SDK、标准 CPython 3.11、离线 Cargo 缓存和 Python wheelhouse。交互验收需要进程运行在已解锁的自有测试用户桌面。SSH shell 可用于构建，桌面用驱动自身的权限探针确认。Windows 驱动归档由同一 v6 冻结驱动源码原生构建一次，或使用已核对且保留三成员原字节的既有归档。若需原生构建归档，固定源码上的命令如下。

如果只有经校验的源码 tar，构建原驱动时需将 COMPUTER_USE_BUILD_COMMIT 指向已审查的源码标识，因为归档没有 Git 元数据。记录原驱动 ZIP 的 SHA-256，并让冻结基线和候选用同一个 ZIP。下面的隔离组包入口会检查 source.tar、归档、wheel 标签、安装的三个驱动文件和实际加载的 .pyd。--agent-fixture 只用于现有 WinForms 测试助手所需的 Python 依赖。基础 SDK 组包可省略该选项。 组包及安装验证脚本

原件涉及 已验证边界、通道恢复后的验收配方。

原件 `cua-docs:evidence/sdk-rust-packaging-20261110/windows-x64-integrated-8fda82a3/README.md`。 内容摘要 `c2dd71ba460db20f`。

[同月目录](INDEX.md)
