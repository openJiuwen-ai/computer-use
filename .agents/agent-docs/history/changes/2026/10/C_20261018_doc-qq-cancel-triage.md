---
topics: ["window-observation"]
relations:
  related: ["I_20261018_cua-0007"]
sources: ["cua_issues:issues/CUA-0007/evidence/qq-cancel-triage.md"]
---

# QQ 菜单 AXCancel：B 离线分诊

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

值得独立登记为局部provider兼容操作限制，但不是本轮修复候选。 QQ7.0.1(52892)登录页“更多选项”的原生Cancel声明存在，项目和Codex对当前菜单执行后均未关闭；项目显式App Escape实际关闭。修复gate明确不成立：相同原生动作双方均失败。

建议登记时：type: control、origin: provider_compatibility、cause_confidence: likely、P3（局部菜单关闭、无数据改变、已有单个公开Escape恢复）。事实层可以confirmed地记录“双方nativeCancel未产生菜单关闭”；具体提供方取消处理／事件桥接为何无效仍unknown，不能把likely写成已定位内部函数。若日后影响其他核心模态或Escape也不可靠，再重评分。

## 验证及边界

Apple的kAXCancelAction说明其用于模拟取消按钮操作；AppKit的cancel action表示取消操作。它表达取消意图，没有规定它是Escape事件的别名，也未承诺所有提供方菜单在声明它后一定按应用预期撤下。

AXUIElementPerformAction请求指定无障碍对象执行动作，返回AX错误码。当前NativeActionUnit.executeNativeAction验证精确动作声明、目标和范围后只调用一次AXMessaging.performAction；AX success后返回派发结果，没有验证菜单已消失。因此本次dispatched未误报verified。

原件 `cua_issues:issues/CUA-0007/evidence/qq-cancel-triage.md`。 内容摘要 `a7129c478224aaee`。

[相关 · \[macOS\] QQ 登录页菜单声明的原生取消不收起菜单，显式 Escape 可恢复](../../../issues/2026/10/I_20261018_cua-0007.md) · [同月目录](INDEX.md)
