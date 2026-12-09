---
topics: ["input-routing"]
relations:
  follows: ["I_20261017_cua-0002"]
sources: ["cua_issues:issues/CUA-0002/issue.md#L77", "cua_issues:issues/CUA-0002/issue.md#L79", "cua_issues:issues/CUA-0002/issue.md#L81"]
---

# [macOS] 腾讯会议设置侧栏的原生点击只切换高亮，未触发页面导航 · 调查与处置补记

原卡 `CUA-0002` 中的调查与处置，按各段落注明的日期依据编入 2026-10-17。

## 证据与状态

原段落标明的日期。

A 记录机制及范围，ready 等待优化端取舍；未修改产品实现。

原件 `cua_issues:issues/CUA-0002/issue.md#L77`。

## 证据与状态

原段落标明的日期。

B 审阅本轮项目／Codex 两组元素与坐标截图、公开调用及前轮同机制报告，确定 P2、接受兼容性限制的处理方向；转 verifying，等待 A 补充本轮重复视觉导航／返回证据。未修改生产实现或构建，未关闭问题。

原件 `cua_issues:issues/CUA-0002/issue.md#L79`。

## 证据与状态

原段落标明的日期。

A 提交三次同构建项目截图坐标导航／返回及设置窗口清理记录。B 审阅 verification.md、新增两次快捷键截图和对应树，重新计算证据索引的 24 个文件字节数／SHA-256（全部一致），并独立重新比较三次返回页正文 (200,50)-(710,630)（均与初态逐像素相同）。据此关闭为 accepted_limitation。适用范围限本卡版本、主机及 shared＋允许前台辅助配置，不声明严格后台、全部 Qt 控件或腾讯会议整体通过。重新评估触发条件保留在 fix.md。

原件 `cua_issues:issues/CUA-0002/issue.md#L81`。

[原记录 · \[macOS\] 腾讯会议设置侧栏的原生点击只切换高亮，未触发页面导航](I_20261017_cua-0002.md) · [同月目录](INDEX.md)
