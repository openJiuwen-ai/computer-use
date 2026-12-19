---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-066/attempt-001/evidence/independent-spin-controls/comparison.zh-CN.md"]
---

# Scribus 数值编辑的实机对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

D11-066 使用 23b7738 和签名驱动 5fa79e15，D11-072 使用 bf45f84 和 98b39ca7。两个原始运行提供可以交叉核对的路径证据。下面的三个控件有各自的身份和接收条件。

D11-066 e53，Style Manager 窗口 11，PID 417／CG7519，Font Size 元素 905，原生 t915 AXIncrementor · 2070 AXFocused 成功后，2071 确认焦点就是 t915，选区已知，keyboardEditing 为 replace、就绪且无内部子编辑器。2072 发送定向键序列，并使用 AXSelectedTextRange。2094 的 Tab 仍命中 t915 · 2078 在替换后读到值 12。Tab 后 2100、2115 读到值 10，控件失焦。e54 独立点 Done，e59 保存。

## 验证及边界

e5、e24、e56、e58 始终使用主窗里的 t33（AXIncrementor）。e5 AX 聚焦后键盘替换就绪，独立 Return 后 100→35。当时 Scribus 处于后台。e24 和 e56 仅进行了五次 prepare_receiver，读取始终报告焦点仍是 t3，AXValue 未到请求值。e24 激活将原前台 Safari PID438 切到 Scribus PID417。e56 已经是 Scribus 前台，仍调用了激活、AXRaise 和 AXMain，最后的指针就绪校验未通过。两次都没有发出请求的文本、键盘提交或鼠标点击。

e56 请求 2241、2299 列有独立 Properties scope6。e57 的 F2 后 2321 起该 scope 及其配套窗口消失。随后 e58 的精确 t33 从原先不可后台准备改为可用，2374 在原窗口的数字位置 (435.5, 782.5) 定向点击，2375 证明 t33 接收焦点并声明 ready，2376 替换，2398 Return。2404 读到 50，公共图也反映放大。该记录证明窗口前台状态本身不足，也证明关掉 Properties 后同一原生对象的低干扰路线恢复。

原件涉及 相同缩放控件的正反结果、可证伪的最小实机对照。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-066/attempt-001/evidence/independent-spin-controls/comparison.zh-CN.md`。 内容摘要 `ae846c929468db25`。

[同月目录](INDEX.md)
