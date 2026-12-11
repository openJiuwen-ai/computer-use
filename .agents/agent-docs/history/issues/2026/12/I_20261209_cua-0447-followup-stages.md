---
topics: ["project-evolution"]
relations:
  follows: ["I_20261208_0732_cua-0447-d04-011-recurrence-apply"]
sources: ["cua_issues:issues/CUA-0447/issue.md#L75", "cua_issues:issues/CUA-0447/issue.md#L79"]
---

# [macOS] Calendar 重复设置界面已应用但导出的事件没有 RRULE · 调查与处置补记

原卡 `CUA-0447` 中的调查与处置，按各段落注明的日期依据编入 2026-12-09。

## 自有本机日程的六次重复已写入原生导出

按原卡更新日编目，段落未给出独立日期。

在 Mac 本机新建独立测试日历，只导入一个固定 UID 的原生事件。通过实际检查器设定每两周周一与六次结束，离开次数字段并读回 6 后，用 SDK 对原 Apply 做一次 AXPress。面板消失后原生导出该日历，核验 ICS 只有一个对应 VEVENT，规则精确为 FREQ=WEEKLY;INTERVAL=2;COUNT=6;BYDAY=MO。已实测可持久化的恢复。历史轮次同样用 AXPress，仍需隔离历史字段提交与本次失焦动作的差别。 实机证据

原件 `cua_issues:issues/CUA-0447/issue.md#L75`。

## 同一个次数框区分可写属性与真实编辑提交

按原卡更新日编目，段落未给出独立日期。

历史轮次通过 native_value_replace 写入间隔和次数，观察到值且 Apply 回执成功，真实 ICS 没有重复规则。现在用同一自有日程和次数框做对照。按当前一次普通 type_text 改 6 为 5，内部提供真实输入焦点与定向按键，Apply 一次后同一 UID 确实导出隔周周一共五次。以旧路线的同一系统 AXValue setter 改 5 为 6，原生返回成功且字段读回 6，控件仍未聚焦，应用没有产生待提交的更改，关闭检查器后独立导出仍为五次。另有创建隔周周一共六次的完整 POC，提交后原生 ICS 核验通过。问题属于把可写值当作真实编辑，后台路线继续使用已验证的实际编辑机制。 实机证据

原件 `cua_issues:issues/CUA-0447/issue.md#L79`。

[原记录 · \[macOS\] Calendar 重复设置界面已应用但导出的事件没有 RRULE](I_20261208_0732_cua-0447-d04-011-recurrence-apply.md) · [同月目录](INDEX.md)
