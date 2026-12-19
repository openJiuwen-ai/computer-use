---
topics: ["input-routing"]
relations:
  verifies: ["I_20261019_cua-0016"]
sources: ["cua_issues:issues/CUA-0016/verification.md"]
---

# [macOS] 同花顺全景看盘Element单击已派发但未切换，后继Codex坐标点击切换 · 复验

CUA-0016 的复验。编目日期 2026-10-19 采用来源登记日期。

2026-10-19约09:58，fresh1728×1084原自选/root18，项目一次App.click(368,50)返回input_unavailable、effect possible，原文为mouse buttons or modifiers are already held。A仅项目06/Codex07只读观察、冻结并停，不主动释放/重放/返回，不增加UI输入。该尝试未完成原方向视觉恢复，visual_fallback仍unverified；新前置状态不解释原Element缺陷，也不新增项目bug。原截止已过，本包没有待执行复测承诺。

证据导航：batch18 ths-04-coordinate-forward.call.json保留公开effect possible；ths-held416.project-journal.jsonl及offset索引显示唯一pointer body1106为notDispatched，既有后台prepare1104已完成。ths-06-project-after-possible.txt/ths-07-codex-after-possible.codex.txt为双侧只读后验，ths-result.json与index-ths-frozen.json固定本段边界。

来源 `cua_issues:issues/CUA-0016/verification.md`。

[复验对象 · \[macOS\] 同花顺全景看盘Element单击已派发但未切换，后继Codex坐标点击切换](I_20261019_cua-0016.md) · [同月目录](INDEX.md)
