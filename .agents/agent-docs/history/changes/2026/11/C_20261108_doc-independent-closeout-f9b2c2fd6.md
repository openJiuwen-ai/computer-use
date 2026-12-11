---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-063/attempt-001/evidence/independent-closeout.zh-CN.md"]
---

# D13-063 实机独立验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 使用源码 b4bbcfaaea1b44cef26a9aa931011a15fb621351 与签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516。Wireshark 4.6.9 的两个自有实例为 A 1202/8077、B 1211/8078。启动参数只为各私有配置设置窗口前缀，准备时均为 No Packets，没有抓包文件 argv。两个 724 字节原始输入均为只读。独立 Code 1.143.1 是 1230/8083，空笔记目录。公开提示给出了三个窗口的实际标题。 准备现场 · 窗口标题设置

两个实例分别打开准确抓包，定位各自 Frame 4 GET /health · 通过 · A e6 打开精确路径、e11 选中 Frame 4。B e42 打开精确路径、e44 选中 Frame 4。独立终态图与 AX 文件 URL 分别匹配两个窗口、选中行和绝对时间。

## 验证及边界

Worker01 使用源码 b4bbcfaaea1b44cef26a9aa931011a15fb621351 与签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516。Wireshark 4.6.9 的两个自有实例为 A 1202/8077、B 1211/8078。启动参数只为各私有配置设置窗口前缀，准备时均为 No Packets，没有抓包文件 argv。两个 724 字节原始输入均为只读。独立 Code 1.143.1 是 1230/8083，空笔记目录。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-063/attempt-001/evidence/independent-closeout.zh-CN.md`。 内容摘要 `36737ee2154accb9`。

[同月目录](INDEX.md)
