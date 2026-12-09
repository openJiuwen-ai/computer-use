---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-TIER-APP-02-real-application-effect.md"]
---

# WRITE-TIER-APP-02：TextEdit后台粘贴未见预期文字

原始问题快照 `WRITE-TIER-APP-02-real-application-effect`。日期 2026-11-01 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已修复并实机验证，SDK 已合入当前分支 39170cbf。后台剪贴板命令按需建立真实 key window 后定向发送；四项首次生效，全局键鼠为 0。

新 owned Untitled 的正确编辑区收到一次合法单行 paste(" ／ paste 🚀")。实际定向准备和4个postToPid、clipboard恢复、cleanupcomplete；FIRST图空白，字段值空／选区[0,0)。独立后续Return真实产生唯一LF／[1,1)，没有预期粘贴文字。后续五scope只读补证已完成，范围与历史基线限制见下文；当前没有wrong-target正证。


## 定位或复核

后台 AX focus 不能证明 AppKit 菜单命令已有接收窗口。修复 clipboard 命令准备，在 exclusive 下必要时将原目标窗口置前，继续使用 postToPid 定向键盘；不因效果未知重放。冷后台夹具、同应用跨窗口、后台与前台 TextEdit 四项均首次粘贴成功；冷后台为 tier 2，同应用已就绪／前台为 tier 1，均无全局键鼠输入。

原 cbbbb 源码的机制回归失败、候选通过；34 项 Python、3 组原生及架构检查通过。夹具文本系统缺陷另修并保留原负例，不能将旧夹具阴性算作 SDK 证据。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-TIER-APP-02-real-application-effect.md`。

[同月目录](INDEX.md)
