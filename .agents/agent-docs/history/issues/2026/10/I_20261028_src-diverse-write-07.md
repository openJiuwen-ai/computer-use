---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-07.md"]
---

# DIVERSE-WRITE-07

原始问题快照 `DIVERSE-WRITE-07`。日期 2026-10-28 采用原件引用的最早有日期批次。

## 来源所载现象

状态：当前 SavePanel 原整值替换 API 首效已实机验证；旧 OpenPanel 对照保留。当前走 AXSelectedText，未据此归因旧逐字符分支的全部性能改善。

Keynote save Go To path field 1383 replace with full owned path exceeded deadline; effect input may have partially executed, no character progress in receipt. Fresh read showed actual full value [本机路径] cursor 73.


## 定位或复核

原生 NativeReplacementUnit 在替换内容开始后，每个字符前连续执行两次完整验证，中间没有查询或副作用。已去除这一重复组合；首次字符的选区前后验证、后续逐字符完整校验、原期限和部分派发/清理合同均保留。原始超时是输入被部分执行的真实缺陷，另行补齐成功不清除此缺陷。

离线机制测试、原生/架构及相关 Python 回归已通过，独立代码审查未发现问题。实机在独立本地空白 Keynote 文稿的 OpenPanel GoTo 字段，以相同 /tmp 初值和精确 104 字符路径进行一次 typeText(..., replace=True)：


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-07.md`。

[同月目录](INDEX.md)
