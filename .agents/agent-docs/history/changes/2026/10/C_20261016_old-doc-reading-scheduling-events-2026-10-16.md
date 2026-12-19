---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-reading-scheduling-events-2026-10-16.zh-CN.md", "document-revision:9133f9270670e86e7d4e5df0f69547b68e7c81c8"]
---

# [Windows] Windows 分批调度与事件辅助等待：实现及验收

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

2026-10-16。本轮实施讲述人对齐方案的 G／H 首期。公开接口仍为 Computer → App → Element；事件只唤醒已有的有限刷新，不直接写入观察事实，也不新增模型方法。

NativeRead.cs 保留广度结构和缓存属性优先。每 32 个结构对象或约 150 ms 后，可见 Document／当前焦点取得一个正文与来源的采集机会。提前文本使用 600 ms 调度配额，只在总预算尚余 500 ms 以上时开始；同步调用不保证在配额内返回。结构完成后最多连续优先两个阅读对象，再给普通 FIFO 队列机会；隐藏诊断文本不抢占早期结构。所有分支继续保留，文本关系发现的新对象进入同一结构队列。

## 机制与选择

深层布局、隐藏慢文本 · shared／exclusive 各 3 轮，共 12 轮；正文完整、独立按钮仍可观察、每次仅一次 nodes 查询

同夹具旧版本对照 · 2 次；深布局和隐藏慢文本均复现“结构／预算完成前未取得正文”

原件 `cua-programmatic-toolkit:docs/research/observation/windows-reading-scheduling-events-2026-10-16.zh-CN.md`。 版本 `9133f9270670e86e7d4e5df0f69547b68e7c81c8`。 内容摘要 `3f2f352d15887492`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9133f9270670e86e7d4e5df0f69547b68e7c81c8/docs/research/observation/windows-reading-scheduling-events-2026-10-16.zh-CN.md)

[同月目录](INDEX.md)
