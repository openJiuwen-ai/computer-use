---
topics: ["input-routing"]
relations:
  follows: ["I_20261022_cua-0023"]
sources: ["cua_issues:issues/CUA-0023/actual-payee-caret.md"]
---

# [macOS] Calc直接单元格输入首次只到首字符后停止，已有值单元格替换也在准备拒绝 · 后续记录

CUA-0023 的后续记录。编目日期 2026-10-23 采用来源登记日期。

发现及复验日期 2026-12-08，原任务批次 os-omni-macos-2026-12-03，任务 #01 和 #02。独立 macOS 15.2 客体在一份本轮预算的空白交易行中输入原收款人 Roof Crew。每次核对后台 SQLite 的交易笔数、总额，随后取消草稿。

之前的驱动只写入 R 并报告部分派发。此时真实键盘再按 o，原框的值变成 Ro。AX 焦点报告用于创建收款人的菜单项。菜单项的焦点不可写，字段声明列表补全。通过菜单项自身的 AXSelectedTextMarkerRange 及 AXUIElementForTextMarker 查询，两个端点都指向原编辑框。该表单没有提供可用的字段到列表的 AXOwns 关系。

在已确定的本地键盘输入中，新增证据只用于继续字面文本。SDK 在每次后续按键前核对原窗口和真实插入点。元素调用和同窗调用分别一次交付完整 Roof Crew。把焦点改到同窗独立 Search 字段后，系统为当前选择返回新接收者，旧字段不再匹配。独立账本保持 2 笔、总计 12200 分。选择端点未知、落在其他编辑器、项目可独立取得焦点以及普通快捷键有相邻回归。

来源 `cua_issues:issues/CUA-0023/actual-payee-caret.md`。

[原记录 · \[macOS\] Calc直接单元格输入首次只到首字符后停止，已有值单元格替换也在准备拒绝](I_20261022_cua-0023.md) · [同月目录](INDEX.md)
