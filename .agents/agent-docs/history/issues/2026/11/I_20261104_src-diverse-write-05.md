---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-05.md"]
---

# DIVERSE-WRITE-05

原始问题快照 `DIVERSE-WRITE-05`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

journal 2026-10-28T16-01-04-689Z-d0fdc51c-270d-40d9-93b9-13235833f4f2.jsonl L2250：原19/native t121不仅是AXTextArea，真实actions还含 AXPress，description“编辑文本”、AXShowMenu和添加批注；L5838/5845仍有同动作。不能把它当误选的只读描述节点，也不能由Apple双击惯例推出只能每次双击。动作description仅证据，不应用本地化字符串选路。

L6878失败后原t121仍被同引用观察到：AXSelected false→true，AXFocused仍true、编辑接收者仍未确认。这已经证明原失败准备结束时原对象live；未证明随后视觉双击生成editor151/t243时旧t121是否仍live/CFEqual或销毁。同parent/frame不能补该空白，现8c23 P05旧ref.read即可补证，不重写既有probe。


## 定位或复核

状态：当前原Element整值替换仍失败；两个机制候选已有反证，无可交付的通用修复。保留open。

Keynote title placeholder element 19 typeText("Lesson Recap", replace=True) failed pointer preparation; requested input not sent but UI may have changed. Following read showed selected placeholder; visual double-click and editor 151 insertion succeeded. Pending attribution.


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-05.md`。

[同月目录](INDEX.md)
