---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/window-catalogue-chrome-ab/actor-replay.zh-CN.md"]
---

# D01-056 和 D01-057 候选原任务复跑

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

两个 attempt-002 已按冻结定义在宿主准备。公开提示逐字节复制各自 attempt-001/control/dispatched-public-prompt.md，素材与原始历史输入和上轮副本逐字节相同。准备记录与旧运行分别保留。Worker01 运行包用 runner/worker01-94c66ae.json。先完成同一 worker 的交接。

D01-056 · 144d9d7f10ba2aa33e3b1fa714927a7fa0928d25554c530f6b43b533f526ff2c · 854814d1adb0a30cb329dbfa9d1989057e7fca86ca9aa8d43cdbcd4bb845a6c5

## 机制与选择

候选模型在第 2 次工具调用中写出 list_windows(...)，但将该表达式置于 if False，随后读取两个实例的树。实际原生调用中目录查询为零。受保护 PID 413 有 6 条范围明确的查询，其中三条 AX 节点响应分别为 172、24、18 个节点。两次实际写入均是自有 PID 32756 的 AX 动作，独立证据证明只删除了目标 localhost 数据。基线和候选均有 5 次 computer_use，均出现 6 条受保护范围查询。 机制审阅 · 独立业务证据

精确候选宿主实例化的 DeepAgent 工具描述包含已写明的目录步骤，系统提示的 SDK stub 包含方法声明。工具描述为 8594 字符，SHA-256 a3fac3a0edbf556d222d3186d15ac8135d4d5a9155364ee1ec3bfea32909e3d5。系统提示 SHA-256 0678c92477f47add6204532156c9562258ab038e3d711965d89514853b4f329f。代码字段描述只有通用的同步执行和输出说明。归档没有供应商实际模型请求正文。工具契约构造和模型实际写出的调用分别证明本地提供了该方法，以及模型知道方法名。

## 验证及边界

候选首次调用由模型建立 Python Computer()，同次实际枚举应用并调用 list_windows。原生目录请求 5 成功，返回三行且仅一行匹配 Notifications。该 MCP 回执没有图片。下一次调用按同一会话公开引用 app(10).read(window=0) 读取。原生首次正文目录查询请求 8 注册的是自有 PID 33219。归档可分类的 118 条正文读取和准备请求均指向 owned 范围。实际输入也只指向 PID 33219，定向事件的 Quartz 窗口号是 2675。原生归档只有一次连接及握手，末尾 reset 已获确认。

模型在调用 7 的回执观察到 Blocked，随后在调用 12 到达 Privacy，在调用 13 到达 Site settings，在调用 14 返回 Notifications 并再次观察到同一 Blocked 条目。调用 15 的最终详情显示 Notifications Block。候选用 15 次 computer_use 调用和 4 张图片，基线为 12 次和 8 张。范围改善与调用耗时分别判断。 机制审阅

原件 `cua-docs:evidence/replay-200-20261108/window-catalogue-chrome-ab/actor-replay.zh-CN.md`。 内容摘要 `7ea24b913ffdd519`。

[同月目录](INDEX.md)
