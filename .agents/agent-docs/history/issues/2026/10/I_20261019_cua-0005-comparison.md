---
topics: ["input-routing", "window-observation"]
relations:
  follows: ["I_20261017_cua-0005"]
sources: ["cua_issues:windows/issues/CUA-0005/comparison.md"]
---

# [Windows] Windows paste直接发布LF为CF_UNICODETEXT，原生多行Edit实际显示为一行 · 对照

CUA-0005 的对照。编目日期 2026-10-19 采用来源登记日期。

见 本轮材料。toolkit 保存独立测试窗口 PNG；Codex 截图在工具历史已检查，文件保留 screenshot 元数据和 accessibility，不保存或重复解码 PNG payload。原始 Notepad 全窗口文本包含另一窗口标题，仅保留本机；问题库只收正文子树与独立测试窗口图。

原缺陷在正式 toolkit 上复现；已用截图确认 CRLF 路线显示两行。纯 LF 在经典 Edit 上不形成两个原生行，公共正文却显示为两行，进一步说明读取字符串不是视觉效果的替代证据。此处的 CRLF 验证是内容格式兼容路线，不等同于完成鼠标兜底或修复后端。记事本属于相邻正常场景。

操作中一次语义查询因测试端使用了不匹配的 textField 角色而返回 no match/effect none；检查保存的完整观察后改用已观察 ref=3，无输入重放，不将该错误记成产品缺陷。原生测试窗口已关闭。

来源 `cua_issues:windows/issues/CUA-0005/comparison.md`。

[原记录 · \[Windows\] Windows paste直接发布LF为CF_UNICODETEXT，原生多行Edit实…](I_20261017_cua-0005.md) · [同月目录](INDEX.md)
