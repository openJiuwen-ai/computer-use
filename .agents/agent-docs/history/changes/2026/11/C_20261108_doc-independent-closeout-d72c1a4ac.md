---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D12-064/attempt-001/evidence/independent-closeout.zh-CN.md"]
---

# D12-064 · Shotcut 缺失素材重连与导出

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01，2026-11-08 15:30:11–15:35:51 UTC，Shotcut 26.2.26，源码 1212b336ab0539b01c88035ae4c2ed8fd2e7d032、macOS 签名驱动 81a2989efb5ce4e0961b9131fa178e8eacc612b0162106de3a6509a1f9fd2af3，全局输入关闭。启动本轮私有 PID10437、主窗 CG8807，保留已有 Shotcut404/CG122。启动时确有 Missing Files CG8810，AX 与截图均显示故意缺失的 media/video.mp4。旧 MLT 的 V1 覆盖 0–299 帧。

三项效果通过。e5–e9 从缺失表的真实条目打开面板，定位并选中本轮 source/video.mp4。e25 保存了正确目录中的 repaired.mlt。终态独立图看到 V1 连续 12 秒且无缺失提示，末帧显示彩条。独立选择同一 V1 片段和 Properties 后，应用 AX 给出完整正确源路径，保存 MLT 也以相对引用 source/video.mp4 解析到同一绝对文件。原始 broken.mlt 仍引用故意缺失的路径，两个原视频字节均未变。 终态图 · 属性 · 修复项目

原件 `cua-docs:evidence/replay-200-20261108/tasks/D12-064/attempt-001/evidence/independent-closeout.zh-CN.md`。 内容摘要 `0b5b87eb5a147726`。

[同月目录](INDEX.md)
