---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/WIRESHARK-IDENTITY-01-fresh-open-file-reference-rejected.md"]
---

# WIRESHARK-IDENTITY-01：新观察的文件引用随后被身份检查拒绝

原始问题快照 `WIRESHARK-IDENTITY-01-fresh-open-file-reference-rejected`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

旧019新观察后020立即双击身份拒绝，是fresh而非先Close后旧引用；当前同义前台文件双击一次完整打开，只证明当前覆盖。


## 定位或复核

状态：当前 Root501793/01613 同义原API首效已通过（2026-11-03，独立QA前台OpenCaptureFile）；旧1455f275拒绝原因仍未知，未归为模型误用或宣称身份机制已修。

D13-059的019新读取Open选择器给出draft_capture文本891，020立即对它请求双击，报element identity or document context changed、effect none。021重新观察同一公开行890、文本变为930；022对新文本操作后成功打开捕获文件。


来源 `cua_issues:historical/source-records/cua-dataset/WIRESHARK-IDENTITY-01-fresh-open-file-reference-rejected.md`。

[同月目录](INDEX.md)
