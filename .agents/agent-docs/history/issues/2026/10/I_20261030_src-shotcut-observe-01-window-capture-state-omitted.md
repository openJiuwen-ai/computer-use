---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/SHOTCUT-OBSERVE-01-window-capture-state-omitted.md"]
---

# [Windows] SHOTCUT-OBSERVE-01：现代窗口观察与自动图片caption组合遗漏已取得的windowState

原始问题快照 `SHOTCUT-OBSERVE-01-window-capture-state-omitted`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

状态：展示修正已审核集成并已部署固定执行包；组合回归及当前实机采样交付通过。原112写入问题独立保留。priority: null；不以本任务未完成推P2。

112/D12-064的007 capture220原字典为onScreen=false、ownerForeground=false，011 capture275为onScreen=false、ownerForeground=true。原生WindowCapture取SCWindow.isOnScreen并独立采NSWorkspace前台，image_output29969/47452仍保留原字典，故协议/PNG/provenance未丢事实；二者不测遮挡或重绘，不能据此判旧图。


## 定位或复核

当前会话源码 d736cd2b 已包含 05d4eb74（采样状态交付）及 b70cd49f（指导语去重），均随固定 b70／410 运行包部署；上文旧分支候选记录是历史交付状态。Root已确认提交祖先关系、原组合回归及部署清单，不能继续把此卡写成“未合回”。

410 的真实 Downloads 复验中，Root实际查看 client020 图片，核原生日志每个 capture 的 onScreen=true / ownerForeground=true 与默认文字对应，事实按源交付、指导语保留；独立审计。原112的 false,false→false,true状态有机制回归覆盖，本轮未重新制造相同现场，不把当前true,true样本夸大为原现场复现。采样仍不证明遮挡／重绘／图片新鲜度；112输入拒绝保持独立待归因。


来源 `cua_issues:historical/source-records/cua-dataset/SHOTCUT-OBSERVE-01-window-capture-state-omitted.md`。

[同月目录](INDEX.md)
