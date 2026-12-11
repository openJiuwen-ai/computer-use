---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/AUDACITY-STEPPER-01-audacity-speed-stepper-input.md"]
---

# AUDACITY-STEPPER-01：Audacity Speed stepper文字替换未取得编辑资格，视觉输入后生效

原始问题快照 `AUDACITY-STEPPER-01-audacity-speed-stepper-input`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

原exec24／op 1A949702-A43F-48FB-AF4D-3DC9D758C786 的原目标为 native t1546（Speed100，公开显示1543）；完整Children为空，值与SelectedText不可写、Focused可写。两次实际execute仅prepare_receiver，设置AXFocused均返回0，但后验焦点仍是Semitones的 t1548；回执均notDispatched／preparationUnavailable／cleanupcomplete，未发送125正文。公开possible描述准备副作用，不能误认正文partial。

当前已经支持真实incrementor内部编辑器解析；本例没有真实子编辑器或原子整值替换正证。模型意图合理，暂不能证明API误用，也不能由旧失败直接认定当前SDK缺陷。继续待归因，不按App名或角色伪造编辑能力。


来源 `cua_issues:historical/source-records/cua-dataset/AUDACITY-STEPPER-01-audacity-speed-stepper-input.md`。

[同月目录](INDEX.md)
