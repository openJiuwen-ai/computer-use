---
topics: ["input-routing"]
relations:
  verifies: ["I_20261208_cua-0458"]
sources: ["cua_issues:issues/CUA-0458/verification.md"]
---

# [macOS] 网页备注和评语元素的远程指针路线拒绝，原元素仍可聚焦输入 · 复验

CUA-0458 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08，批次 os-omni-macos-2026-12-03，原 #30 同初态的结算单，版本 0a1016ac68c1092ba64ef075aa057a42f5ee1ab7。原备注框在窗口底部 940 以下的 y=1007。原元素声明 AXScrollToVisible；修复后一次普通 click 在同次调用内将它滚到 y=724，重新命中原框，焦点进入 order-note。从定位到点击，TextEdit 始终是系统前台。新订单独立确认货到付款和测试备注；使用一件隔离商品验证同一结算机制。

存在原宿主下的滚动祖先和原元素声明动作时可先准备，保留鼠标滚轮作为无进展时的后备。点击前重新核对原元素的实时命中。

原坐标、焦点、派发路线与独立订单

来源 `cua_issues:issues/CUA-0458/verification.md`。

[复验对象 · \[macOS\] 网页备注和评语元素的远程指针路线拒绝，原元素仍可聚焦输入](I_20261208_cua-0458.md) · [同月目录](INDEX.md)
