---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d11-012-next-point-image/gimp-pair-operator.zh-CN.md"]
---

# Worker01 签名配对复验

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

基线 1212b33，候选 2e16a63，均用签名驱动 81a2989e… 并禁用全局输入。取得 Worker01 明确独占交接后再操作。用两臂各自的新 GIMP 3.2.6 实例、私有配置和同字节原始照片重放机制。原 Inkscape 失败里的 XML Editor 是持久子窗，这次用 GIMP 模式菜单检验同一图像交付边界。保持每臂父窗、子窗和菜单几何在三个验证调用之间不变。 原故障 · 候选签名部署 · 真实 GIMP 几何校准

使用 GIMP 配对操作手册 中的启动与绑定流程，以下配置和生成的 launcher 取代其同名值。待明确交接后才把脚本、照片、census 二进制放入全新 guest 目录。两臂各自记录版本、署名、前台、确切 PID 出生时间、CG 和文件 SHA。只准备一个选中的 Layer Group-3，在 Layer Attributes 确认初始为 Normal，再展开实际模式菜单并读取属性窗合成图。

## 验证及边界

单独 step composite 并确保实际回包是一张父子合成图，具备两个当前图像点位。根据新图确认真实 Multiply 行和范围。前一试验两臂的子窗均为 (113,0) 至 (368,832)，Multiply 行在合成图 (208,582)。减去实际子窗原点得到子窗局部点 (95,582)。同一个数值点直接用于旧合成图，落在不透明父窗区域。若当前几何变化，使用同样方法现场推导坐标，并以新回包复查。

使用确切 popup_ref 和同一点。可先发 step old-map-negative "$popup_ref" "$x" "$y"，只在旧合成图上做无新读的反例，两个运行时都应拒绝且无新图提示。随后将下面的 pending-read-point 作为 一次 MCP 调用发送。代码只读子窗并绑定点位，若点意外被接受也不会派发动作。两臂均应返回 Effect none 和一张同子窗当前独立 PNG。由于现基线已经集成前一范围诊断，两臂主错误都应是 outside selected window's captured scope。

原件涉及 启动和准备、三段证据。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d11-012-next-point-image/gimp-pair-operator.zh-CN.md`。 内容摘要 `df0aba0318cc34d5`。

[同月目录](INDEX.md)
