---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-03-empty-experience-library.md"]
---

# VMRUN-ENV-03：空经验库缺少README导致任务观察批次提前失败

原始问题快照 `VMRUN-ENV-03-empty-experience-library`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：已解决。归属：模型与技能示例；归因证据：已确认。

精确767c原合同允许缺失/空经验库，无README不是环境违反交付；无保护read_text先于app.read引异常，后句未运行。D16-007/其它先read后异常者已观察有效，不能整cell判零效果。


## 定位或复核

状态：环境/技能交付线索，待root归因；不影响后续独立观察完成。

worker01 guest libraryRoot=[本机路径]，未部署README.md。GPT-6.1 Terra在D13-025 client002及D16-008首批尝试按公开经验入口读取README得到FileNotFoundError；后面的app.read未执行。该异常不证明应用观察失败，也不能计作已发点击。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-03-empty-experience-library.md`。

[同月目录](INDEX.md)
