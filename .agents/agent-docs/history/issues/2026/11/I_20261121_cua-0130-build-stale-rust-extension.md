---
topics: ["window-observation"]
relations:
  related: ["I_20261022_cua-0025"]
sources: ["cua_issues:issues/CUA-0130/issue.md"]
---

# [macOS] 新签名 Swift 驱动曾与旧 Rust 读取扩展混用

原问题号 `CUA-0130`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

新后端实机产物的 AX flags 观察仍由旧 Rust 模块解释。


## 原记录的归因与证据

仅重建驱动未更新已安装的读取扩展。


## 证据范围

安装发布的独立多入口检查。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0130/issue.md`。

[相关 · \[macOS\] 本机仍安装 JavaScript 经验包，当前 Python loader 无法导入](../10/I_20261022_cua-0025.md) · [同月目录](INDEX.md)
