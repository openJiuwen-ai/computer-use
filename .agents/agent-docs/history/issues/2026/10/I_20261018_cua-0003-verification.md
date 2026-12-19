---
topics: ["foreground"]
relations:
  verifies: ["I_20261017_cua-0003"]
sources: ["cua_issues:issues/CUA-0003/verification.md"]
---

# [macOS] WPS名称框仅报告祖先组焦点，元素回车拒绝而窗口回车可提交 · 复验

CUA-0003 的复验。编目日期 2026-10-18 采用来源标明的日期。

A串行使用已安装MCP；实际worker84332／driver84333，SHA-256 a8fb902896c6ab29f79790608b050f3fa71e483928bd85ad0e84ad12262bf51a。shared、允许前台辅助；版本／原始证据见本轮索引。WPS12.1.29181，自有GA-WPS-Fill-run-050617.xlsx，明确window19；其他标签／用户文档未编辑。

初始视觉为B1:E30，名称框B1，底部计数120。第1轮：项目click名称框950→replace精确B2:B6，read确认冒号与字符串→element.pressKey Return报无confirmed route，effect称可能改变UI。立即项目完整读回＋Codex独立图树确认名称框仍B2:B6、原B1:E30范围未变。原元素路线失败保留，不能记修复。

观察后明确app.pressKey Return，实际选区为B2:B6五格，名称框B2、公式栏Primary、底部计数5。另两轮先恢复B1:E30，再同样click名称框→replace精确B2:B6→显式窗口Return；目标五格3/3。每轮均保存项目图树，Codex独立图树检查三次终态，未只按名称框或API回执判定。最后恢复B1:E30与计数120，原单元格内容可见保持，未填充格值／保存／创建新名字。

来源 `cua_issues:issues/CUA-0003/verification.md`。

[复验对象 · \[macOS\] WPS名称框仅报告祖先组焦点，元素回车拒绝而窗口回车可提交](I_20261017_cua-0003.md) · [同月目录](INDEX.md)
