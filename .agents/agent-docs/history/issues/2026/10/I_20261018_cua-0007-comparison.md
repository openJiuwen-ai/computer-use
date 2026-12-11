---
topics: ["input-routing", "window-observation", "build-runtime"]
relations:
  follows: ["I_20261017_cua-0007"]
sources: ["cua_issues:windows/issues/CUA-0007/comparison.md"]
---

# [Windows] 无 RuntimeId 关系节点的输入拒绝建议刷新原元素，但原元素读取不能更新其身份 · 对照

CUA-0007 的对照。编目日期 2026-10-18 采用来源登记日期。

测试日期：2026-10-17，Asia/Shanghai；Windows 11 10.0.26200。toolkit 正式 MCP、非 editable wheel 0.0.1、提交 9133f9270670e86e7d4e5df0f69547b68e7c81c8、exclusive。Codex Computer Use 插件 26.1007.71326，经 node_repl / @oai/sky，独立 helper 版本未知。桌面串行使用。未修改产品或系统服务。

全新 CuaMenuLab，初始 File/Tools/Context 计数均为 0，输入 KEEP_TEXT。Codex 首次树显示 File index=2；下一调用点击 2 报 element 2 is not available in cached app state。观察后菜单未展开，下一完整状态 File 改为 index=400；点击 400 再次报同类错误。两次均使用刚观察的索引，没有故意使用旧索引。

随后观察当前截图，依次坐标点击 File → Nested → Apply，独立 fixture state 最终 file=1、tools=0、context=0、text=KEEP_TEXT。截图中的菜单展开、嵌套展开与动作后收起均已观察，证明视觉路线实际完成。

来源 `cua_issues:windows/issues/CUA-0007/comparison.md`。

[原记录 · \[Windows\] 无 RuntimeId 关系节点的输入拒绝建议刷新原元素，但原元素读取不能更新其身份](I_20261017_cua-0007.md) · [同月目录](INDEX.md)
