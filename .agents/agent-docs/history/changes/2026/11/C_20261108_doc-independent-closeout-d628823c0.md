---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-012/attempt-001/evidence/independent-closeout.zh-CN.md"]
---

# D11-012 实机独立验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 固定源码 b4bbcfaaea1b44cef26a9aa931011a15fb621351 和签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516。实际 Inkscape 1.4.4 与历史输入元数据相同，冻结环境写 1.3。只启动本轮 PID 2967、CG 8233 和专用配置。准备时通过原生已显示的「Zoom Drawing」快捷键改变本轮视图，两张未遮罩位图完整可见。随后原件 SHA 仍为 f9d1998a…。原图高 56.25 mm（约 213 px），中心 300 px 圆如需完整可见，需要由任务操作调整位图覆盖。

三条效果判据均失败。模型只读取了本轮 Inkscape，没有向它派发任何写入。独立终态图仍为两个原始矩形位图，工作目录只有同 inode、同 SHA 的输入 SVG。image1、image2 均无实际 clip 或 mask 引用。没有硬边圆、羽化渐变或可比较的对象类型。 独立终态 SVG · 终态窗口

## 验证及边界

Worker01 固定源码 b4bbcfaaea1b44cef26a9aa931011a15fb621351 和签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516。实际 Inkscape 1.4.4 与历史输入元数据相同，冻结环境写 1.3。只启动本轮 PID 2967、CG 8233 和专用配置。准备时通过原生已显示的「Zoom Drawing」快捷键改变本轮视图，两张未遮罩位图完整可见。随后原件 SHA 仍为 f9d1998a…。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-012/attempt-001/evidence/independent-closeout.zh-CN.md`。 内容摘要 `22a247a5c234d841`。

[同月目录](INDEX.md)
