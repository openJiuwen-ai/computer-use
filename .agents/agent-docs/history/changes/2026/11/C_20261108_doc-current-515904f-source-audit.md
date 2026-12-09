---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-062-exact-image-scope-candidate/current-515904f-source-audit.zh-CN.md"]
---

# D13-062 在 515904f 的图像坐标与 AX 行复核

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

精确模态图像坐标的候选已经合入。原候选 36c2801f4529e006e03622c50031c7f9dbc3ee3c 对应集成提交 301e13d9acc2f8eb12e0e1473118b588bd9c73b6，两者稳定 patch-id 均为 52b7e379cd3062576360d357cf8331db65710ef4。后者是 515904f6048b92b75176a42bf9c54b0cedc52bc5 的祖先。当前保留生成局部截图证据的 ReadRefreshGate 和合成时重新核对的路径。无需再次 cherry-pick 或重写。 门控 · 合成复核

合入前失败 · 从 301e13d^ 即 fe0b1b00bbd3cc1e98cea476b27305f780d5f918 提取独立源码，使用同一已合入的 test_exact_window_pixels_do_not_require_a_complete_directory[same]。在模型输出的 mapping_available 断言失败，旧值为 false。

## 验证及边界

Qt AXOutline 行缺失。 两个真实请求 24、39 的原始响应经 515904f 生产解码均是 20 节点。t120 和后来取得的 t142 对应同一 decodeAsTreeView identifier，分别在约 49、51 ms 内返回。各自 AXChildren、AXRows、AXParent、AXWindow 都是原始 -25202，几何为 0×0，截图却有可见的 FTP/9999 行。Python 没收到可还原的那些 AX 行。已集成的 fe0b1b0 只提前扩展已确认的 AXList 焦点路径，且要求成功的 AXChildren 页登记精确子对象。

后段主窗写入因模态生命周期不明被拒绝。 原 actor req232、248 已切换到主窗口的截图绑定，在 begin 返回 a previously observed modal surface cannot be revalidated、effect=none。记录缺少对原模态的正向终止见证。515904f 仍把无法核对的相关模态与当前已确认的输入路径独立检查。读后截图范围证据不代替写入时的模态判定。现有证据不足以缩小这条拒绝的适用条件。 原 actor 归档 · 原生写入门槛

原件涉及 本轮宿主证据、两个独立的剩余边界。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-062-exact-image-scope-candidate/current-515904f-source-audit.zh-CN.md`。 内容摘要 `6c974434da5c912e`。

[同月目录](INDEX.md)
