---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/runner/chrome-pilot/research-group-hit-probe.zh-CN.md"]
---

# D03-032 标签组命中对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

已封存的实际运行显示，Chrome 本地 Research 组头的 AX 元素点击在派发前被拒绝。原生窗口 (22,52,1200,777) 内点击图像 (163,20) 后成功折叠，独立组选页仍选中。组头中心约为屏幕 (184.5,72.5)，与成功点击相差不到一像素。原 AX 命中返回覆盖整个标签条的空组，与真实标签条同级。原日志没有做系统 AX 根细化。 原始对照、日志与图像

在已租用的 Worker01 启动新自有 profile。原任务已清理，原 launch JSON 只作证据。重用 chrome-owned-launch.py 与 owned-research-tabs-probe.py 的副本，在两个副本中分别把 profile 和 PROFILE 绑定到同一个新 experiments/d03-032-…/chrome-profile，留存本次真实 owned-launch.json。原 launcher 有受保护 Chrome 身份检查，若 Worker 的实际受保护身份已改变，先重新建立并记录受保护对象，再用对应本轮检查。保持已有 Chrome 的进程和窗口。

原件涉及 单次只读判别、可选公开 SDK 对照。

原件 `cua-docs:evidence/replay-200-20261108/runner/chrome-pilot/research-group-hit-probe.zh-CN.md`。 内容摘要 `0736aa40400df78c`。

[同月目录](INDEX.md)
