---
topics: ["verification"]
sources: ["cua-docs:ga-action-chain-acceptance-prep-20261102.zh-CN.md"]
---

# 阶段 2／3：当前源码的最小实际验收链

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

document-action 的后台启动后自激活未被系统接受，首次失败时 requested_actions=0，没有进入被测 SDK 操作。已在 setup 阶段对已确认 A 实例显式 read(allow_foreground=True)；之后仍切 B／sentinel，才开始记录被测 action。sentinel 准备也单独记录。没有修改产品选路来掩盖 setup 失败。

explicit-action 原来把整个工具调用期间的 action description 读取都算作派发时元数据依赖。新增 postwrite 观察合法读取了 description，导致错误失败。fixture 现于实际 native action callback 入口保存计数；脚本仍要求 raw dispatch 不依赖 description，把 callback 后观察读取单独报告。没有删除原来的合同断言。

## 验证及边界

每个脚本从当前源码加载 SDK、记录驱动路径／哈希，并拥有独立临时 fixture。界面运行由根代理串行进行。默认 allow_global_input=False；document／web／keyboard-window 脚本可显式传 --allow-global-input，不会自动授予。explicit-action 脚本故意固定 false，并继续检查没有鼠标／键盘派发。

日期：2026-11-02。本页记录本轮实际运行准备及验收陷阱；不是全量历史重认证。

原件涉及 运行边界、最小命令与独立判据、应用菜单的新覆盖、两个已定位的脚本问题、仍不能声称覆盖的 provider 范围。

原件 `cua-docs:ga-action-chain-acceptance-prep-20261102.zh-CN.md`。 内容摘要 `d0b1d03f136ad70c`。

[同月目录](INDEX.md)
