---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-060/attempt-001/evidence/independent-closeout.zh-CN.md"]
---

# D13-060 实机独立验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 使用源码 79450b0daa4491d80711526297f295cc7da9a00a 与签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516。自有 Wireshark 4.6.9 为 PID 99735、主窗 CG 8006，专用配置 D13-060-Expert。确切原抓包以只读方式加载，七帧，初始无显示过滤、详情选中 Frame 1、未打开 Expert Information。独立 Code 1.143.1 为 PID 99749、CG 8010，专用空笔记目录，关闭本轮欢迎页后未登录。

在 Expert Information 定位 TCP Retransmission 并跳转 Frame 5 · 失败 · e5 打开 Expert Information，e6/e7 筛选出一条重传摘要。e12 双击的还是折叠摘要，e13 主窗仍显示 Frame 1。e16 通过另一个主窗口显示过滤器定位到 Frame 5，实际没有从 Expert 记录跳转。

## 验证及边界

Worker01 使用源码 79450b0daa4491d80711526297f295cc7da9a00a 与签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516。自有 Wireshark 4.6.9 为 PID 99735、主窗 CG 8006，专用配置 D13-060-Expert。确切原抓包以只读方式加载，七帧，初始无显示过滤、详情选中 Frame 1、未打开 Expert Information。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-060/attempt-001/evidence/independent-closeout.zh-CN.md`。 内容摘要 `78799d75b53b335d`。

[同月目录](INDEX.md)
