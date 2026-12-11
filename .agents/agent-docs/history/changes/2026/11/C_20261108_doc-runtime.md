---
topics: ["target-binding", "build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/firefox-receiver-focus-dedup-live/RUNTIME.zh-CN.md"]
---

# Firefox 接收者准备候选的签名封包

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

基线是 0d3b6d6e67fbe5437441b03bdf51ba18c168fe73、macOS 原生源码树 9e3c080e9f1bd829feb29970563689bcc5fcc384、签名驱动 2168d4a5cf2110d7d2371e0876daa8a99faf68a9b267c64eec57102abe440c75。既有包已由这次的归档和签名验证器重新独立解包，1847 项清单和严格深度 ad-hoc 签名均通过。此步骤只读取宿主归档。 采用的基线 · 既有文件级回执

提交 d4da6cfe9bc654293ef4a6ccfdef0eb0820f84cf 的只读宿主检查确认是干净的基线直接子提交，原生源码树 c3835b3b16f2f30dc7de42aaddbdf02868e6f0cc。新增一个跟踪 Swift 文件，跟踪总数是 1843，预期运行清单 1848 项。脚本缺省仍要求原规模 1842，实际封包必须显式使用经审查的新计数，避免悄悄忽略新增文件。候选已在宿主封存并完成 Worker01 文件级交接。 只读预检 · 已完成宿主封存

## 验证及边界

脚本在独立临时目录从确切 Git 归档复制构建输入，执行仓库标准 uv run --offline --no-dev computer-use-build。候选工作树只读。先复核所有跟踪文件在构建前后字节一致，包括原生生成文件，再将新驱动的 ComputerUseDriver.app 放入候选的独立源包。签名与之前一样，标识 local.computer-use.driver，类型 ad-hoc，无团队证书。需要本机已有的 Swift 工具链及 uv 缓存，离线依赖缺失时停止。

原件涉及 宿主构建与复核、Worker01 文件级交接。

原件 `cua-docs:evidence/replay-200-20261108/catalog/firefox-receiver-focus-dedup-live/RUNTIME.zh-CN.md`。 内容摘要 `356ebc97ddcaba6f`。

[同月目录](INDEX.md)
