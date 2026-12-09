---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_cua-0457"]
sources: ["cua_issues:issues/CUA-0457/bank-editable-content.md"]
---

# [macOS] 仍可见的原控件无元素点击路线，同窗口图点能完成相同动作 · 后续记录

CUA-0457 的后续记录。编目日期 2026-12-08 采用来源登记日期。

发现与验证日期 2026-12-08，批次 os-omni-macos-2026-12-03。第 13 题原付款方 OpenBank Rewards Card、Rainy Day Savings 账户，保留初始金额 682.45 和非字段焦点。账单输入框中心命中它自己的编辑内容，两者由 AXEditableAncestor 明确关联。旧普通点击拒绝，新点击把焦点从导航按钮移到原金额框；120.00 替换 682.45，同一模拟账户只新增一笔 120 的付款。步进器和另一编辑器仍须独立寻址。原聊天消息在单独复验中一次右击弹出菜单。 所验证的是原普通点击与一笔业务写入。

原调用、接收者、15 个位置与真实账单

来源 `cua_issues:issues/CUA-0457/bank-editable-content.md`。

[原记录 · \[macOS\] 仍可见的原控件无元素点击路线，同窗口图点能完成相同动作](I_20261208_cua-0457.md) · [同月目录](INDEX.md)
