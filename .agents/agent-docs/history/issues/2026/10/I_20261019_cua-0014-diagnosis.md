---
topics: ["project-evolution"]
relations:
  follows: ["I_20261019_cua-0014"]
sources: ["cua_issues:issues/CUA-0014/diagnosis.md"]
---

# [macOS] Finder列表文件行Element单击因cell命中路径未获确认而拒绝选择 · 定位

CUA-0014 的定位。编目日期 2026-10-19 采用来源登记日期。

旧Python将AXCell识别为layout后仍排除在LAYOUT_ROLES外，故row→直接cell→AXStaticText日期命中在派发前拒绝。该层现有明确真实失败、普通原生复现与修复后同机制实际通过，cause可由likely提升confirmed，归属公共Python toolkit。

只允许macOS明确row的直接cell、cell非hit本身、精确原生hit为AXStaticText/AXHeading/AXImage，继续现有被动属性、完整action/children和parent证明，既有Actuator/SelectionBasis和原生精确hit检查。没有全局透明cell、换坐标、AXSelected setter、Open/Confirm、双击或重放，也没修改native/C9路由或抢前台。

实机日志显示新scope不是仅shape推断：batch10 exec366把cell t25与静态hit t26的role/编辑声明/actions/children/parent纳入basis，背景prepare31完成后唯一body37；state由未选变README.md且Unrelated不变。batch12 exec376 cell t365/hit t370、exec378 cell t374/hit t379同类basis，分别唯一pointer body263/329，均foreground=false且cleanup complete。

来源 `cua_issues:issues/CUA-0014/diagnosis.md`。

[原记录 · \[macOS\] Finder列表文件行Element单击因cell命中路径未获确认而拒绝选择](I_20261019_cua-0014.md) · [同月目录](INDEX.md)
