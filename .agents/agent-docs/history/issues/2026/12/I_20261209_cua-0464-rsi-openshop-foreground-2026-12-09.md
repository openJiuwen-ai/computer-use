---
topics: ["foreground", "verification"]
relations:
  follows: ["I_20261208_cua-0464"]
sources: ["cua_issues:issues/CUA-0464/rsi-openshop-foreground-2026-12-09.md"]
---

# [macOS] 末态只看应用窗口或树，桌面前台与实际可见内容另有差异 · 后续记录

CUA-0464 的后续记录。编目日期 2026-12-09 采用来源文件或批次日期。

四道原题均在自己的客机恢复了 Lucas 的种子账本。六笔新单与 22 次保存评价可以通过订单、商品、事件序号和模型实收的 GUI 对上。#28–31 依次为 50/51、43/44、44/45、52/53。每道题唯一的计分缺项都是前台应用。终态文件和应用事件均按原题保留。四题的逐项数据与各自尝试

在 #28、#30 用作最终确认的公开桌面读取中，SDK 实收 OpenShop，之后模型没有发出其他 GUI 请求。四次终态桌面的菜单也都显示 OpenShop；订单页和账号可见。四份官评均另行取得 OpenAppShell / local.osomni.opentwitter。只读母版中两个应用各有正确的 bundle 和签名身份，二者的可执行文件均名为 OpenAppShell。控制器首先向 System Events 查询前台，后备路径使用 NSWorkspace 或无障碍 API。它没有保存本次使用的路径、同次 PID 或窗口编号，因此目前不能确定评分采样时的前台身份。

这四次结果保留官评 FAIL。若今后工作需要确认前台矛盾的原因，应保留同次评分 API 的取值路径、进程、应用路径及同时刻可见窗口。12 月 3 日各题的初始及终局证据可在原卡按当时的运行记录查证。前一批原卡

来源 `cua_issues:issues/CUA-0464/rsi-openshop-foreground-2026-12-09.md`。

[原记录 · \[macOS\] 末态只看应用窗口或树，桌面前台与实际可见内容另有差异](I_20261208_cua-0464.md) · [同月目录](INDEX.md)
