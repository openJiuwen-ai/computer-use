---
topics: ["target-binding", "input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/WINDOW-INPUT-02-desktop-keyboard-auxiliary-window.md"]
---

# WINDOW-INPUT-02：捕获辅助子窗改变Desktop普通窗口候选，键盘准入stale

原始问题快照 `WINDOW-INPUT-02-desktop-keyboard-auxiliary-window`。日期 2026-10-31 采用原件引用的最早有日期批次。

## 来源所载现象

随后未读新 Desktop，唯一 computer.typeText('qa02') 在发送前报“destination changed or is unknown”／effect none。新观察与原 PNG 的 Search 仍空，没有重放。原日志末次 post-input focused-window 查询 L11022 返回 AXStatus=-25204／raw absent／focusedWindow=null，之前四次均为 status0→248。谁清除了绑定以源码与实际相同 capture 的核对为准，不能把本次空值直接断言为真实窗口切换。

fullseal：24,744,990B，SHA 58132960a57a300403d8b1e24acc10725beaeb826d65ef5e82fc7a5c1e253517，已独立核全摘要。原桥 reset／exit0、按期释放，PDF 摘要不变。见 Root 精确诊断索引、原 004、原 005、封存。修复继续定位原 cache／操作结束交接，不把首操作成功写作整个问题解决。


## 定位或复核

post查询未知误清原绑定的确定性代码缺陷，已由真实sampler／DesktopUnit／Input／只读交接生产组合红绿测试固定；已捕获child的冲突与缺证不得升级normalready的反例也已通过。562d经独审、Root组合构建签名和冻结验证后，原Preview同capture的CmdF与qa02分别一次首效成功，树与实际AppPNG一致，HID4＋8／cleanup complete。

本轮13次FocusedWindow getter均status0，post未知未自然重现；原ordinary1334≠focused248，此capture也未进入可选typed child分支。因此代码机制的关闭依据是生产回归，不把GUI阳性写成这些分支实机已覆盖。后续自然场景继续补覆盖，不重复同配方期待偶发状态。封存审阅、Root效果及逐行核验。


来源 `cua_issues:historical/source-records/cua-dataset/WINDOW-INPUT-02-desktop-keyboard-auxiliary-window.md`。

[同月目录](INDEX.md)
