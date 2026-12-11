---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/codex-meeting-coordinate-click-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# Codex 点击腾讯会议已预约会议：本次请求与派发证据

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

统一日志同时保留 image UUID 和 senderProgramCounter。将链接基址 0x100000000 加 sender offset 后，用相同 UUID/哈希的二进制离线定位，而不是按日志分类名称猜测实现。

15:51:03.457547 · SystemFocusStealPreventer，log[7a9d3056da169167800c]，0x100754d9c · 执行了该组件的初始化路径；不能据此宣称系统前台已切换或已恢复

## 机制与选择

坐标单位 · 本次 1440×960 图像对应 720×480 窗口；历史 cursor 日志吻合半倍率转换 · WindowCapture 默认按窗口 frame 大小输出，仅按 maxDimension 缩小；point 用捕获尺寸与 frame 比例换算 · 两边均有图像到屏幕转换；图片像素不能直接互用

路线选择 · 本次日志确认坐标控制器；sendClick → postToPid 为静态代码与日志关联还原，未捕获最终 post · 后台优先 windowDirected；目标窗口已在前台且命中确认时优先 systemPointer；Python 只选择一个固定 offer · 不应把这次成功直接解释为 Codex 使用了 HID；项目也有窗口定向鼠标路线

原件 `cua-programmatic-toolkit:docs/research/control/codex-meeting-coordinate-click-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `f1043bfa850aa5dc`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/codex-meeting-coordinate-click-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
