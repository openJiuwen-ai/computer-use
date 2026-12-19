---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0395/issue.md"]
---

# [macOS] Pages 夹具按英文应用名查找，漏掉本地化文稿窗口

原问题号 `CUA-0395`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D06-058。

## 现象与触发条件

在中文 macOS 用已安装的 Pages 打开唯一隔离源文档，按验收器的窗口发现逻辑定位它。

原夹具只找英文应用名，中文“Pages文稿”的原窗口未定位，首轮卡在准备。

attempt-001 归档结果初态未成立，入口 public_sdk_scripted，驱动 SHA-256 055ad9407753a602e9abcd9f10ec4672e495d55082a1f735bce2de2f09fa9c87，全局许可 false。 原轮控制记录


## 原记录的归因与证据

夹具或评分。失效发生在任务夹具匹配，实际文稿窗口能从应用目录取得。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0395/issue.md`。

[同月目录](INDEX.md)
