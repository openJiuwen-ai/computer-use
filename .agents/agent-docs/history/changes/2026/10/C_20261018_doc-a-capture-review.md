---
topics: ["window-observation"]
relations:
  related: ["I_20261018_cua-0006"]
sources: ["cua_issues:issues/CUA-0006/evidence/20261018-B-sync-diagnosis/a-capture-review.md"]
---

# A 离线截图采集审阅：CUA-0004 / CUA-0005

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

日期：2026-10-18（Asia/Shanghai）。A 仅阅读源码、冻结日志、已保存图树和官方资料；本阶段没有 GUI/MCP/焦点操作，没有运行新截图探针，没有改动生产源码、驱动或旧 A 证据。桌面由 B 独占。

结论：现有证据没有定位到“项目复用旧 PNG”或“把 SCStream idle 当作新图”。项目实际使用单次 SCScreenshotManager.captureImage；新 capture 的调用时间和 UUID 不能证明应用已在这段时间内绘制了对应 AX 值。旧失败和本轮成功的 Bili 主窗口 ID、进程及几何一致，简单的遮挡、冷 worker 和错误选择小窗解释均缺乏支持。仍需区分应用未提交新画面、AX 更新时序、事件消费和系统捕获结果。

## 机制与选择

所有对照使用同一明确原生 ID、PID、文档、固定几何。原异常有可能存在待消费输入时，不再发正文/BackSpace/Return，不根据 empty 或旧图重放。先记录现状，独立标记每个观察是否引发了变化。

1 · 发生冲突时只观察：AX→capture→AX，有界取0.2/1/3秒的后续样本；保存每次各自区间、原生 ID/owner/frame、URL、值/选区、PNG和解码像素 hash、共享流诊断。不要以“相同 hash”为失败条件 · 区分正常的采集非原子窗口与跨多次持续矛盾；确定 AX 是先变、后变还是未变 · 相同像素可以是正确的静态画面；不同全图 hash 也可能仅是光标/hover

## 验证及边界

原始依据：A 冻结 journal、A 捕获流诊断。旧 A 实际 driver 为 a8fb902896c6ab29f79790608b050f3fa71e483928bd85ad0e84ad12262bf51a。

NativeImages.collect · 每次调用 port.capture，将返回 image ID 绑定为新 WindowImage；未发现跨 read 的图像字节缓存。见 capture.py。 · 新绑定不是图像内容新鲜度证明。

原件 `cua_issues:issues/CUA-0006/evidence/20261018-B-sync-diagnosis/a-capture-review.md`。 内容摘要 `49b375b19bffd1cf`。

[相关 · \[macOS\] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界](../../../issues/2026/10/I_20261018_cua-0006.md) · [同月目录](INDEX.md)
