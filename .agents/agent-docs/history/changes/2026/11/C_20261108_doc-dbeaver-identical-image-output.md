---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-052/attempt-001/evidence/dbeaver-identical-image-output.zh-CN.md"]
---

# D13-052 的重复截图交付

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

审查对象为实际 DBeaver 26.2.3 运行 20261108T201512Z-deeb9fbb，SDK 3f09733fe4e0570e0767ed99a19d75676f4ce6f9，签名 macOS 驱动 2168d4a5…。事务取证按 MCP executionId 编号。下文 e43 是原始会话的第 47 次工具调用。

e43 脚本先调用 app.element(248).click() 打开 Pending transactions，再执行显式 app.read(view='both', full=True) 并打印该次观察文本的切片。点击原生请求 1613 派发完成。随后有两次独立的 native capture，应用、会话、窗口实例、native 窗口 13、surface scope12 均相同，对应公开 Window 11。两个 capture token 各自不同，原生变换均为 [1,0,0,1,87,110]。交付尺寸 965×451，无缩放。

原件涉及 两张截图的来历、哪层已经去重、整轮图片计数、可缩小的交付范围。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-052/attempt-001/evidence/dbeaver-identical-image-output.zh-CN.md`。 内容摘要 `eef63d49192622ff`。

[同月目录](INDEX.md)
