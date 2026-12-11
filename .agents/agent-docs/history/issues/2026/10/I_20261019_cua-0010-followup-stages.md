---
topics: ["input-routing", "window-observation"]
relations:
  follows: ["I_20261018_cua-0010"]
sources: ["cua_issues:issues/CUA-0010/issue.md#L18", "cua_issues:issues/CUA-0010/issue.md#L27"]
---

# [macOS] QQ音乐已观察搜索框缺少元素输入与点击准备路线 · 调查与处置补记

原卡 `CUA-0010` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 原子操作对照复核（2026-10-19）

原段落标明的日期。

分别判定：元素输入D、元素单击D、清除X坐标单击B。 Codex原件click(68)确实是元素点击，不是坐标。该点击出现下拉，但与后来项目元素click的业务页不同，需补同初态配对；随后App.typeText不能证明一次指定元素输入通过。清除X则是双方对应坐标单击均未清空。项目视觉＋App输入／清理链只记恢复，原Element两项未修。

本次只复核历史证据，没有新增实机操作或修改产品；项目复验、恢复能力、优先级与处置分别保留。

原件 `cua_issues:issues/CUA-0010/issue.md#L18`。

## 当前处置（2026-10-19）：P2，延期，原元素问题未修复

原段落标明的日期。

正式MCP候选319维持运行时，A已用项目自己的新鲜截图→公开坐标click→App.typeText完整输入唯一ASCII，并用项目和Codex各自原PNG核对。随后项目Cmd+A→读图确认只选自有串→BackSpace，双方PNG确认空placeholder，乐馆页及00:00未变。没有Return、播放或登录。因已有成本有限的公开输入／清理路线，B将“基本搜索无项目可行路线”的P1担忧重评为P2局部元素操作缺口，决定延期；不是fixed或accepted_limitation。

visual_fallback=verified仅指这一次已有caret的运行中主窗口完整链。清理阶段ownerForeground从false采样为true，不证明全后台；不外推冷态、所有输入、稳定多轮或Element能力。AX两侧仍没有query Value，核验依据是PNG。原指明元素的插入／点击失败继续保留，真实hit/receiver关系仍未知，cause_confidence按问题库枚举更正为unknown；不是撤回已定位的Python拒绝位置。

展示将AXUnknown的RoleDescription“文本框”当作主角色且未说清输入未知、错误又称ordinary container，B另记P3诊断／展示改善，本轮不改代码。不能凭本地化描述放宽接收者／命中保护。以下P1／未验证描述是原发现阶段历史，当前证据见末尾与verification。

级别 · P1候选：基本搜索输入尚无已验明的项目恢复路线；最终严重度待B/root确认

原件 `cua_issues:issues/CUA-0010/issue.md#L27`。

[原记录 · \[macOS\] QQ音乐已观察搜索框缺少元素输入与点击准备路线](I_20261018_cua-0010.md) · [同月目录](INDEX.md)
