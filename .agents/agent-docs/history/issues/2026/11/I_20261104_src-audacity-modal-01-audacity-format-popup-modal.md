---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/AUDACITY-MODAL-01-audacity-format-popup-modal.md"]
---

# AUDACITY-MODAL-01：Audacity可见WAV格式popup坐标点击被modal守卫拒绝，主对话框按键恢复

原始问题快照 `AUDACITY-MODAL-01-audacity-format-popup-modal`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：项目执行；归因证据：已确认。

剩余Element范围已在当前原API重现：逻辑WAV元素声明AXWindow为Export，实际可见菜单是另一popup；定向事件仍投Export，菜单关闭却未选择。现有后端未取得原叶到真实popup接收端的可用合同。


## 定位或复核

状态：部分修复：原 captured App.click 子范围已修复并经首效验证，已集成 cf528abd（2026-11-02，候选 61363b27）；旧 034 Element 路线仍单独保留，未宣称修复。旧历史回执和补救事实保留。

任务：D12-004；环境：guest exclusive；原驱动：54795c9f84db7a47ecbc4067f1028400ca651042e813000f4dd13338f5bff809。


来源 `cua_issues:historical/source-records/cua-dataset/AUDACITY-MODAL-01-audacity-format-popup-modal.md`。

[同月目录](INDEX.md)
