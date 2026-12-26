---
topics: ["verification"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-failure-classification.md"]
---

# 大树真实测量：失败样本分类

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

所有失败目录保留，不覆盖、不并入成功延迟比较。下列记录区分 harness、测量器开销、外部环境和 SDK 原始返回。此归类没有改产品、fixture、预算，也没有另外操作 UI。

large-tree-baseline · 首读约 5993 ms 成功；公开文字同时含 3 unknown Large tree item 000 和 4 button Large tree item 000，harness 绑定断言失败；finally 又因 node.properties=None 解析异常未补全报告 · harness 缺陷。首读原始证据有效，整轮失败。后续两仓同用已有公开 role+name path，fixture 不变；诊断解析已修。

## 验证及边界

主 agent 的独立 foreground-observer 实测：Unix 时间 1794034012.49，前台 bundle=com.apple.loginwindow，focusedWindowTitle=登录。该原始观测由主 agent 工具获得并通过协作消息告知；本文件据此记录，未假称在 SDK 首读日志中直接出现了锁屏字段。它发生在第一次失败首读之后，不单凭这一时间戳反推精确锁屏起点；两次失败均在已确认锁屏的验收阶段，故本轮按外部条件阻断归类，待解锁再用新输出验证。

只读 ps 独立确认 fixture PID 63034 仍存活，命令精确为自有 LargeTreeProbe.app/Contents/MacOS/LargeTreeProbe --output .../large-tree-fixture/runtime。它没有重启或退出。state.json 仍为 ready=true、closed=false、500 controls/20 groups、windowNumber=2982；这些是 fixture 创建时写入的状态，不能独自证明锁屏后 AX 仍可访问或窗口当前可见。

原件涉及 锁屏与 fixture 存活证据、SDK/native 实际返回：没有 nativeError 代码、后续处理。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-failure-classification.md`。 内容摘要 `529750d44cd59e2d`。

[同月目录](INDEX.md)
