---
topics: ["input-routing", "foreground"]
sources: ["cua-docs:codex-cua-repeat-click-decision-20261104.zh-CN.md"]
---

# Codex CUA 重复类型点击：选路、准备与前台恢复

设计或调查。日期 2026-11-04 采用来源标明的日期。

CUA 的普通元素点击同样没有打开这个控件；随后由调用方改用箭头坐标点击，菜单才打开。坐标调用期间确实发生了“腾讯会议置前 → Codex 恢复前台”。这不是 CUA 在同一次元素点击内自动补救成功。

CUA 原生点击路径也有完成判断盲点：AX 动作被包装层视为完成后，没有确认菜单出现；包装层甚至会忽略部分 AX 错误。因此不能把 CUA 当作每条路线都正确的基准，也不能用它正常返回反证本项目的失败不存在。

## 验证及边界

目标：[本机路径] Computer Use.app/Contents/MacOS/SkyComputerUseService。

版本：26.1022.1001641，build 1001641，arm64；进程 PID 99481。

原件涉及 1. 本轮结论、2. 现场操作与时间线、3. 元素点击的判断流程、4. 不能把 CUA 工具正常返回当作 AX 成功、5. 坐标路线与前台恢复、6. 对本项目整改的具体约束。

原件 `cua-docs:codex-cua-repeat-click-decision-20261104.zh-CN.md`。 内容摘要 `7131d1410a3e5046`。

[同月目录](INDEX.md)
