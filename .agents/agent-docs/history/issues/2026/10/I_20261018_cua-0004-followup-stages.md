---
topics: ["input-routing"]
relations:
  follows: ["I_20261017_cua-0004"]
sources: ["cua_issues:issues/CUA-0004/issue.md#L81", "cua_issues:issues/CUA-0004/issue.md#L84"]
---

# [macOS] 百度网盘搜索入口在元素输入准备时改变，新浮层编辑器需重读后重新指定 · 调查与处置补记

原卡 `CUA-0004` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 证据与状态

原段落标明的日期。

B复核：A新构建验证没有重现完全相同的准备阶段拒绝，却发现另一次单次正文派发后先读空、随后出现完整query及新页面，无Return；后续旧ref点击的stale不能改写为原输入未派发。原身份拒绝与新时序现象分别保留。Codex Raise后图树收敛，但不是项目自身恢复；项目随后只清自有query，未完成三轮新editor正文恢复。当前处置为补证，仍diagnosing／priority未定，不记fixed或accepted_limitation，也不能按P2已恢复放行GA。下一步固定对象／窗口与构建，区分准备身份变化、输入消费、AX更新和绘制，禁止自动继任或重放。新CUA-0005相似，但未证明同机制、不合并。

原件 `cua_issues:issues/CUA-0004/issue.md#L81`。

## 2026-10-18 后续图树诊断拆分

原段落标明的日期。

后台 AX 新值／截图旧画面已用 Codex 同意图和解除遮挡实验确认，单列 CUA-0006，不再把这部分与本卡搜索编辑器重建混为一谈。Baidu8.8.8包内另有外层keyup1600ms+400ms、内层input2000ms+400ms自动搜索实现；root本轮exec398只发送SYNCBA1普通insert/key_sequence，立即AX读回后稍晚路由转searchNew，没有Return。Codex只AX setValue(SYNCBA2)时路由未变、顶部字段AX已新；仅Raise后像素更新。这些分别说明应用自动导航与后台绘制，不证明本卡输入准备时的身份变化已修复。

原入口焦点打开新TextArea、旧上下文拒绝的机制仍保留diagnosing；本次未放宽对象／文档守卫或自动改投。新原件归入CUA-0006的20261018-B-sync-diagnosis证据，与本卡互链。

原件 `cua_issues:issues/CUA-0004/issue.md#L84`。

[原记录 · \[macOS\] 百度网盘搜索入口在元素输入准备时改变，新浮层编辑器需重读后重新指定](I_20261017_cua-0004.md) · [同月目录](INDEX.md)
