---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/tencent-meeting-ax-navigation-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 腾讯会议切页后的 AX 树与按点查询不一致

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

不能再把现象概括为“腾讯会议没有这些无障碍信息”。本轮通过公开 AX 查询读到了“加入会议”“快速会议”“预定会议”“共享屏幕”的按钮对象、名称和几何，但它们不在普通窗口子树遍历的可达范围内。同时，前三个按钮位置的应用级和系统级按点查询都停在一个空容器上。

这将问题定位到应用通过 macOS AX 暴露的关系与命中结果，而不是本次 SDK 展示压缩删除了已经采到的按钮。具体是腾讯 NX 视图的页面生命周期、可访问性过滤、命中顺序还是缓存更新导致，需要继续追踪实际回调；尚不能声称某个内部函数就是唯一根因。

## 机制与选择

可验证的方向是为不完整的原生观察增加有界的补充发现：在已有窗口几何与图像范围内按点查询，从所得对象回溯父链，验证 PID／原窗口关系后补采实际可读的子树。保留“普通子关系发现”和“按点／父链发现”的不同来源，不伪造缺失的父子边。

该路线仍须用最小原生场景验证断开的父子关系、不同页面同矩形容器、旧页面对象、重复命中和预算耗尽。不能直接把所有补采对象当成当前可点击元素，也不能用名称、相同矩形或 AXRaise 取代真实指针命中／动作语义。这个方案尚未实施或验收。

原件 `cua-programmatic-toolkit:docs/research/observation/tencent-meeting-ax-navigation-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `3b1961eb2863969f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/observation/tencent-meeting-ax-navigation-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
