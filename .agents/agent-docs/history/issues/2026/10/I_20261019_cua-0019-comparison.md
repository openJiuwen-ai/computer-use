---
topics: ["window-observation"]
relations:
  follows: ["I_20261019_cua-0019"]
sources: ["cua_issues:windows/issues/CUA-0019/comparison.md"]
---

# [Windows] 父窗观察中已读到的原生模态内按钮仍被按父窗判定为受模态阻挡 · 对照

CUA-0019 的对照。编目日期 2026-10-19 采用来源标明的日期。

2026-10-19，同会话串行桌面对照；toolkit源码MCP先reset并退出。Codex官方computer-use插件版本26.1007.71326，使用其Skill规定的@oai/sky接口；底层helper版本未取得。两者均观察同一个自有原生owner／owned modal，未交换元素引用。

Codex父窗截图与树均展示真实模态，索引12是Accept in modal，13是编辑器。第一次按返回窗口及索引12点击报element 12 is not available in cached app state for ModalFixtureV2.exe。重新读取得到新的窗口状态与同一索引12后，第二次点击报同类错误，随后停止该路线。独立夹具accepted始终0，typed为空、guard仍KEEP_UNCHANGED。没有坐标输入或人工恢复；对照结束已reset。

这说明该版本能读取这个模态子树，但本轮索引操作未完成。不能据此说Codex已解决本缺陷，也没有证据把其缓存错误归于toolkit的父窗模态边界机制。toolkit的显式模态选择后元素点击成功；其坐标兜底仅在自建模态原始PNG上另行验证。

来源 `cua_issues:windows/issues/CUA-0019/comparison.md`。

[原记录 · \[Windows\] 父窗观察中已读到的原生模态内按钮仍被按父窗判定为受模态阻挡](I_20261019_cua-0019.md) · [同月目录](INDEX.md)
