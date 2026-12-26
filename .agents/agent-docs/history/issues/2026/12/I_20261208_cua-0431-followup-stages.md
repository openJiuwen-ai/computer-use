---
topics: ["project-evolution"]
relations:
  follows: ["I_20261208_0356_cua-0431-d12-011-file-panel-go-to-folder-background"]
sources: ["cua_issues:issues/CUA-0431/issue.md#L42", "cua_issues:issues/CUA-0431/issue.md#L68", "cua_issues:issues/CUA-0431/issue.md#L72"]
---

# [macOS] REAPER Load Script 文件面板路径快捷键依赖置前 · 调查与处置补记

原卡 `CUA-0431` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为原生文件面板选路。 P4。

REAPER 的同一 Load Script 面板、同一原定向快捷键，后台时无候选，显式置前后成功打开目的路径框。

P4 因果边界已落实到原面板的这一按键。当前 AppKit 夹具中实际输入的附属面板也复现无候选，尚需定位原 REAPER 原生端点在后台与前台的变化。

原件 `cua_issues:issues/CUA-0431/issue.md#L42`。

## 补救与验收

原段落标明的日期。

接受这一处需置前的文件面板限制。原任务同窗、同按键的对照已证实，显式点击测试面板空白处后一次定向 ⌘⇧G 就打开路径框。

原件 `cua_issues:issues/CUA-0431/issue.md#L68`。

## 本轮接收端对照

按原卡更新日编目，段落未给出独立日期。

标准 AppKit 附属打开面板的原生测试核对了宿主、当前焦点和独立视图服务。后台时，宿主事件接收监测收到了键，分别定向送给宿主窗口与真实服务窗口均未打开路径框。前台夹具在焦点保护处停止，实际前后台证据使用原 REAPER 同窗对照。对这条 Load Script 操作，保留一次显式置前作为可用恢复，应用此时已读到正确面板。 原生接收记录

原件 `cua_issues:issues/CUA-0431/issue.md#L72`。

[原记录 · \[macOS\] REAPER Load Script 文件面板路径快捷键依赖置前](I_20261208_0356_cua-0431-d12-011-file-panel-go-to-folder-background.md) · [同月目录](INDEX.md)
