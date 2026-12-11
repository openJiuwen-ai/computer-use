---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/interaction-surfaces-20261009.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# 弹出界面的观察与输入路线修复

研发或验收记录。日期 2026-10-09 采用来源标明的日期。

日历会话 2026-10-09T08-03-37-668Z-OA5ZFc 中，主窗口树包含弹出编辑器，输入前的强制点击却把鼠标窗口认作主文档；实际命中独立 popover 后，被窗口一致性检查拒绝。选择该 popover 再按键，又要求它成为应用报告的键盘窗口。单独读取它时还可能只剩菜单栏。

这三种失败来自同一个建模错误：把 AX 包含范围、WindowServer 鼠标表面和键盘接收窗口当成同一个对象。

## 机制与选择

日期：2026-10-09。范围：macOS 原生后端；公开 API、桌面模式和显式读取约定不变。

## 验证及边界

原生编译、macOS 单元测试、TypeScript 类型和文档检查通过。

陈旧焦点／实际焦点转移用例通过；原生文件面板完成路径输入及选择，并通过桌面不变采样。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/interaction-surfaces-20261009.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `95f5a4694ab2fdb9`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/acceptance/2026-10/control/interaction-surfaces-20261009.zh-CN.md)

[同月目录](INDEX.md)
