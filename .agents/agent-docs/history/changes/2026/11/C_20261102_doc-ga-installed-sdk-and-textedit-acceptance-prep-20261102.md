---
topics: ["build-runtime", "verification"]
sources: ["cua-docs:ga-installed-sdk-and-textedit-acceptance-prep-20261102.zh-CN.md"]
---

# 已安装 SDK 的原生构建与 TextEdit 验收准备

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

2026-11-02。仅准备命令和脚本，本记录对应的原生构建、权限检查与 UI 场景尚未执行。实际执行由根代理顺序进行。已有包装检查见 SDK 包装记录。

后续 scalar 准备、pointer-window 焦点等修改稳定后，应使用新的完整快照，不再用下文的旧 wheel 代替最终版本。准备好的入口：

## 机制与选择

构建前记录安装位置、资源目录是否原本存在、两份驱动 hash。此命令会正常物化资源，但不启动驱动。

使用安装包的构建入口；不使用仓库的 uv run，不修改主工作区环境。

## 验证及边界

row_identity_workflow.py --text-chain-only --long-text 已有独立模型／回调判据，可用安装包重跑。它需要同目录 artifact_json 等 helper，直接 python -I script.py 会丢掉测试 helper 搜索路径。可先导入并验证安装 SDK，再仅添加 tests/manual 路径，用 runpy 执行：

此命令不添加仓根或 computer_use_engine，也不经 uv 重装 editable。原生 fixture/helper 从测试源码编译，产品驱动仍由已安装 SDK 的默认解析器定位。旧 harness 记录的仓库生产源码 hash 只能视为工作区元数据；安装包的真实版本以独立 inventory、实际 module 和 driver hash 为准。

原件 `cua-docs:ga-installed-sdk-and-textedit-acceptance-prep-20261102.zh-CN.md`。 内容摘要 `10cc76700f1f5418`。

[同月目录](INDEX.md)
