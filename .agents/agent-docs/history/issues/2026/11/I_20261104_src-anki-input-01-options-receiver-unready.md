---
topics: ["target-binding"]
sources: ["cua_issues:historical/source-records/cua-dataset/ANKI-INPUT-01-options-receiver-unready.md"]
---

# ANKI-INPUT-01 — Options原字段替换receiver准备未就绪

原始问题快照 `ANKI-INPUT-01-options-receiver-unready`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：项目执行；归因证据：已确认。

原正确字段替换停在接收者准备，额外点击后可编辑；当前同义原API内AXFocused失败后由Gate选择定向指针准备、选区和正文后首效成功，归于元素输入准备的历史能力缺口。


## 定位或复核

状态：2026-11-02 当前原 API 首效验证通过，无新增补丁；历史失败保留，未证文字部分发送。

046原opt1388.typeText(0,replace=True)返回native receiver context notready/no requested input，但public effectpossible保留准备影响；后观察后048元素点击再替换成功。不是已证GoTo选择范围/Firefox身份根因，不用补救抹掉原none requested/possible UI双层状态。


来源 `cua_issues:historical/source-records/cua-dataset/ANKI-INPUT-01-options-receiver-unready.md`。

[同月目录](INDEX.md)
