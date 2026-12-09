---
topics: ["window-observation", "preview"]
relations:
  follows: ["I_20261022_cua-0024"]
sources: ["cua_issues:issues/CUA-0024/issue.md#L19", "cua_issues:issues/CUA-0024/issue.md#L82"]
---

# [macOS] Preview父面板子树交付的路径字段被模态阻挡，显式模态Window字段可用 · 调查与处置补记

原卡 `CUA-0024` 中的调查与处置，按各段落注明的日期依据编入 2026-10-23。

## 2026-10-23 根因修复与独立验收（当前判定）

原段落标明的日期。

已确认 toolkit 原生输入范围解析错误，并有限关闭为 fixed。旧逻辑只用父观察 surface 计算 modal 阻挡，没有使用原 Element 最初已记录的最近 sheet。真实 AppKit 最小场景中，父树与模态树的字段、最近 sheet 均经 CFEqual 证明相同；Apple 的 AXWindow 对 sheet 返回所附父窗口，不能代替最近交互范围。没有删除模态保护。

修正保留原 node、surface 和 App 根，仅在原始 sheet 身份复验、新鲜窗口目录确切对象比较及已确认后代关系成立时，用它计算输入范围。派发前原根存活及原元素 owningWindow 校验保留。没有应用名特判、额外点击、换模式或未知效果重放。

B 持续持有同一字段/sheet/父窗：旧冻结 driver 1a8bf135… 替换被 blocked_by_modal/none；候选 5db20de6… 同一原字段公开 replace 精确成功，三对象持续 CFEqual，前台未变。父 Search 元素及显式绑定原 parent surface 的底层 node=nil 键请求仍正确拒绝。

A 独立使用实际加载冻结候选的 worker17590/driver17593，在真实 Preview 父 Open 树读取 sheet990→原字段993，P111 一次 Element.typeText(path,replace=True) 后 P112 同字段读精确值，P113 与 Codex C109 原图/值一致；未使用显式 modal 字段绕过。P114 指定父 Search933 replace 正确 blocked/none，P115 模态字段未改。

原件 `cua_issues:issues/CUA-0024/issue.md#L19`。

## 2026-10-23 Codex配对补测（仅记录）

原段落标明的日期。

重建Open根5／GoTo模态8。父窗口sheet612继续read得到PathTextField678；P029对其replace在blocked_by_modal／none停止，P030旧路径及全选0:76未变，ChatGPT前台。Codex C017对当前GoTo实际字段单次setValue同目录成功，C018路径精确正确；Codex没有项目父surface代理这一寻址层，因此这是同一可见目标的有限比较，不冒充相同父代理对象／CFEqual已证。

另以显式模态字段423补齐严格元素替换：空值、选区0:0、ChatGPT前台时，P036与C027都写入精确67字符目录，双方后验一致。父引用受阻与显式模态成功继续分开，支持调查发布引用与surface对齐；不删除模态保护。新建面板关闭、原图未编辑，未修复。

本节更新旧文中对照缺失的当前判定，不覆盖历史版本证据；状态仍为diagnosing。详见配对补测总报告，本次原件索引为evidence/codex-pairs-20261023.json。

原件 `cua_issues:issues/CUA-0024/issue.md#L82`。

[原记录 · \[macOS\] Preview父面板子树交付的路径字段被模态阻挡，显式模态Window字段可用](I_20261022_cua-0024.md) · [同月目录](INDEX.md)
