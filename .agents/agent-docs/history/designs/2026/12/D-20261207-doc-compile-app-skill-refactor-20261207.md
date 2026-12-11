---
topics: ["agent-integration", "architecture"]
sources: ["cua-docs:jit-compilation/compile-app-skill-refactor-20261207.zh-CN.md"]
---

# 让通用 Agent 维护应用经验类的 Compile 重构提案

设计或调查。日期 2026-12-07 采用来源文件或批次日期。

2026 年 12 月 7 日，设计基线 d2177a92。本文中的 experience、草稿接口和 SDK 子类绑定都是拟新增能力。设计原型及其验证见第 5 节。

建议把 Compile 的编写流程做成一个 Skill。 用户照常与宿主 Agent 对话，成功操作后说“把刚才的加法编译一下”。同一个 Agent 借助自己的代码编辑能力，在计算器经验类里增加一个普通 Python 方法。以后任何连接到同一用户经验库的 Agent，都能在现有 computer_use 工具里查签名，调用 computer.app("com.apple.calculator").calculate_add(106, 35)。一次业务调用可以包含多次 SDK 操作，中间无需再请模型决定下一步。

## 机制与选择

1 · SDK 绑定与身份 · 无插件时原 SDK 测试通过。有插件时，普通和经验方法操作同一个 App 范围，已获得的对象保持原修订。应用重启后新对象解析实时身份，定向输入保留原能力。按标题或会话整数查找仍遵循原绑定语义，有确定的稳定应用身份时才附加经验。首版在 macOS 真机验收，Windows、Linux 各自验证身份来源和驱动。

2 · MCP 用户库与 Skill · 实现 describe/edit/verify/publish 与同一份编写说明。默认返回签名和精简核验结果，按需读源码及详细回执。查目录时仅解析源码或派生索引，绑定执行对象或验收时才加载本用户的已选类。对注册进来的经验代码帧纳入现有取消范围，测在发出部分输入后取消、核对效果及重新连接。现有 worker 的 Python 跟踪只识别工具脚本文件名，这里需要明确修改并回归。[现有执行与取消边界][runtime]

原件 `cua-docs:jit-compilation/compile-app-skill-refactor-20261207.zh-CN.md`。 内容摘要 `c8411744f0449374`。

[同月目录](INDEX.md)
