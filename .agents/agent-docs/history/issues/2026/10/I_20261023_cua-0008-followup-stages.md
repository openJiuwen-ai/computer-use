---
topics: ["input-routing"]
relations:
  follows: ["I_20261018_cua-0008"]
sources: ["cua_issues:issues/CUA-0008/issue.md#L18", "cua_issues:issues/CUA-0008/issue.md#L67"]
---

# [macOS] 豆包侧栏的元素点击已派发但未折叠，Codex点击同按钮有效 · 调查与处置补记

原卡 `CUA-0008` 中的调查与处置，按各段落注明的日期依据编入 2026-10-23。

## 2026-10-23 修正阶段当前判定

原段落标明的日期。

本卡仍为 diagnosing：坐标收起已有实效修复，原元素 AXPress 历史失败仍 unknown。 v4 冻结驱动 09c8c5ab0f836b5fea308ba48e0d71729db0f44d11af0e5e45c6e4763046bb4f 在同一长驻 worker85059／driver85487 内三次独立冷态均真实收起，项目与 Codex 只读后验一致；每臂仅业务 down1／up1，无额外 primer。原目标的坐标视觉恢复已 verified，不能由此把旧 AXPress 根因改为已定位或关闭整卡。

已补严格冷态 Codex 首击：无项目 pointer 预热仍能收起，但实际发出屏外 (-1,1441) 的额外 down/up 后才发送请求点手势。本项目不复制。旧项目通用 AppKit 新冷窗口实测 application down1/content down0、down 时真实 keyWindow none，证明后台通知收据不足以准许内容首击。v3 在请求发送前将该后台能力标不可用，按既有授权准备前台；两份冷夹具唯一点击及后续输入/保护值已通过。

A 的 v3 冷豆包 P308 未收起：唯一请求鼠标尚未发送，ForegroundAssist 的激活等待耗尽；WindowServer 同请求内明确拒绝发往正确宿主6569的 expired request。v4 在同一原生执行边界使用同驱动的短命入口，NSApp 创建前核原进程身份、只调用一次公共 activate；父保留原模式、范围、模态、期限及最终检查，再准备原 AX 窗口，不再追加 SLPS 鼠标激活式选择。丢失回执与取消不授权重放，未新增一秒预算。静态实际 AppKit 证据确认两种调用上下文使用不同激活通道；事件时间0如何转成系统adjusted time仍未知，不宣称已还原该系统内部算法。

v3 另通过真正冷态 shared assist0 的零请求保护、真实非key面板和WPS clean文件的B2点击→输入→保存文件核对（A1 GUARD/B1 Target保留）。它们与豆包业务失败分别记录。冻结SDK/驱动SHA f5f4c644…a54ca，391项通过/1项环境跳过，1299份协议对照及架构检查通过；不把后续外部源码改动倒填成已验版本。

原件 `cua_issues:issues/CUA-0008/issue.md#L18`。

## 2026-10-23 早期再现与准备阶段定位（修复前记录）

原段落标明的日期。

元素臂在起始505c/实际driver1a8bf135…单次AXPress收起成功，旧失败本轮未复现，不关闭。坐标臂在冻结5db20de6…再次失败：A P124实际是元素1045.click()、原生AXPress展开；不是坐标展开。稳定观察后P127唯一窗口坐标(309,28)收起已派发，P128/C112仍展开，Codex C113对应点单击成功。原始execution63/65与后验保留。

B先用坐标展开作准备的成功臂，以及真正AXPress展开后22s内的成功臂均不能抹去原失败。明确使豆包真实激活后再失活，新SDK以AXPress展开、稳定观察、约22s后唯一项目坐标收起，P214重现无收起；独立Codex C211随后同点成功。两者末端down/up都到宿主6569/窗口18502、全局(989,363)，系统前台64483未切换；排除本臂“误投Browser6573/18500”或“只有全局前台点击才可用”的解释。

失败准备包含process key-focus、applicationActivated与AXMain；AXFrontmost由false变true后FocusedUIElement仍暂无，直到请求鼠标序列之后才出现WebArea。旧CUA18合同不把后台通知当按钮内容就绪，505c重设计却以foreground／／backgroundPrepared接纳；receipt.keyWindowPreparation来自请求参数而非真实keyWindow实测。已定位到准备证据升级为点击admission的候选因果层，不能据此断言特定AppKit/WebKit分支，也未证明独立同冷态下Codex第一击仍成功。

project失败时有无UI的相邻Swift编译负载，Codex对照在之后，原件明确记录；不把该一臂独断为失活状态的唯一因果。早先监听器对MouseEntered取NSEvent.subtype退出的臂不作完整事件证据，新v2才完整。非递增随机事件序号与本次原始局部坐标数值差异均未得到充分失败因果，不能据此改代码。

原件 `cua_issues:issues/CUA-0008/issue.md#L67`。

[原记录 · \[macOS\] 豆包侧栏的元素点击已派发但未折叠，Codex点击同按钮有效](I_20261018_cua-0008.md) · [同月目录](INDEX.md)
