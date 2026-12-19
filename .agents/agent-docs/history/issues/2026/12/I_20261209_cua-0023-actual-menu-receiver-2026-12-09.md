---
topics: ["input-routing"]
relations:
  follows: ["I_20261022_cua-0023"]
sources: ["cua_issues:issues/CUA-0023/actual-menu-receiver-2026-12-09.md"]
---

# [macOS] Calc直接单元格输入首次只到首字符后停止，已有值单元格替换也在准备拒绝 · 后续记录

CUA-0023 的后续记录。编目日期 2026-12-09 采用来源标明的日期。

2026-12-09 在隔离客体中，Actual 的 Food 类别建议同时报告 AXSelected=true、AXFocused=true 和 settable.AXFocused=true。SDK 将 F 写入稳定交易行的原类别框后，真实前台的下一个布局键 l 仍进入该框，原生读值从 F 变为 Fl。程序强保留原编辑器与窗口。焦点项、原框和 WebArea 返回的文档选区起止端点都精确指向原框。显式切换到同窗独立 Search 后，其自身收到 x，选区两端均与原类别框不同，原类别框变为不可读。

该测量用相同的 #02 官方初始化器、全新预算和冻结专项 Swift 驱动 126866b5。实际 PID 942、SHA-256 bfdecd9ef7817b9f0a69fe0b9614033cefebaaebc4584d088c848f733c8d3364。输入后的建议从 Food 变成 Bills (Flexible)。离开编辑后，原 −$640 SkyJet 交易的同一主键将类别从 NULL 保存为 Bills (Flexible)，其余列和其他交易保持原值。提交的确切时刻未采样。实测前账本 · 最终账本

对于 #01 Payee，在只替换原生 Swift 二进制的四臂中，空草稿插入 Roof Crew 从基线 R 到候选 Ro，已有交易替换 City Clinic 从基线 C 到候选 Ci。两组的完整姓名均为 0/2。两个候选现场分别高亮可聚焦的 Grocery Store 与已有 City Clinic；四臂的起止选区均属原 Payee。两次候选都报告部分派发，取消或退出后交易与编辑前一致。两笔替换都以原交易 UUID 核对。此前 #02 联合候选中的三个新收款人创建项则都能一次写全，随后模型显式选择，三笔最终通过官评。已有 Payee 建议与 Food 的下一布局键属于不同实机样本。

来源 `cua_issues:issues/CUA-0023/actual-menu-receiver-2026-12-09.md`。

[原记录 · \[macOS\] Calc直接单元格输入首次只到首字符后停止，已有值单元格替换也在准备拒绝](../10/I_20261022_cua-0023.md) · [同月目录](INDEX.md)
