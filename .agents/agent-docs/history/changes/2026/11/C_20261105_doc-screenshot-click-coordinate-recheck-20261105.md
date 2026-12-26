---
topics: ["input-routing", "window-observation"]
sources: ["cua-docs:screenshot-click-coordinate-recheck-20261105.zh-CN.md"]
---

# 三平台截图到点击坐标复核

研发或验收记录。日期 2026-11-05 采用来源标明的日期。

2026-11-05。用户反馈腾讯会议的截图与点击有严重偏差，要求重新检查 macOS、Windows、Linux。随后要求独立测量 DeepSeek Flash 的图片定位。模型实验单列在 实验记录。

本轮源码为 develop 的 5142b3dd5b9aae6064457371882492b5d4aedc4e。重新执行 computer-use-build 后，macOS 原生驱动 SHA-256 为 ed52a643dfc4b18199f772304d519b42c6a73c87671555ae81dbab93c85b410b，与今早 DeepAgent 连接记录中的驱动哈希相同。macOS 主机为 26.6.1、arm64。

## 机制与选择

检查顺序包括实际 PNG、客户端传递的图像字节、原图像素到采集图像素的映射、窗口拼接、原生屏幕映射、输入事件和独立应用回调。项目现有测试用于补充具体路径的验证。

## 验证及边界

单独记录模型返回点、交付 PNG、采集映射、原生事件点和应用接收点，按证据定位偏差阶段。

当前腾讯会议实例包含模型选点误差和主界面输入接收条件。对一次失败应逐段分析其实际路径。

原件 `cua-docs:screenshot-click-coordinate-recheck-20261105.zh-CN.md`。 内容摘要 `8ff21e6c501ee3ff`。

[同月目录](INDEX.md)
