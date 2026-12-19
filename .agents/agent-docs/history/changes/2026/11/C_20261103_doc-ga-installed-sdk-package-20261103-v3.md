---
topics: ["build-runtime", "verification"]
sources: ["cua-docs:ga-installed-sdk-package-20261103-v3.zh-CN.md"]
---

# 2026-11-03 SDK 安装 v3 验收快照

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

本次没有发现默认 SDK 依赖、sdist／wheel 资源遗漏、安装路径回落 checkout 或新增 Swift 文件漏包问题。v3 安装环境的实际原生构建、权限检查、Web 回调／提交效果链、TextEdit 自有文件保存／关闭与默认纯桌面读取已通过，完成后的源码／安装内容／runtime 一致性也已核对。TextEdit 首次 setup 失败及其独立清理保留完整边界。本页范围内没有剩余包装或安装验收阻塞，不再追加机械复验；本页不更新主实施进度，也不单独宣告整个 GA 目标完成。

## 机制与选择

以下保留已采用的分段入口，子代理没有代执行。上述实际验收已结束，不应重新运行这些命令覆盖首次证据；新的复验必须改用新的日志和场景输出目录。所有命令仅在子进程移除 PYTHONPATH／PYTHONHOME 并使用 -I，不修改 HOME、不替换根仓驱动、不经 uv run 重新引入 editable 包。SDK 后续启动的 Python 子进程也不会继承 checkout 的 PYTHONPATH。

先记录正常 runtime 物化前后的归属，并保留根仓 driver 的 hash；此命令会正常物化安装包资源，但不会启动 driver：

## 验证及边界

用户明确授权本轮自有临时窗口后，根使用同一 site-packages SDK 与 bef01e… driver 完成 .artifacts/desktop-public-input-34qr30dh 及 .artifacts/write-stages-fkk_sxjm。前者七个公开桌面命令各一次派发，输入／caret／提交／滚动／拖动实际效果、原目标／guard、所测释放及后观察均正确；后者一次背景准备后的全局元素 click 成功，再对同一元素的明确 sibling 命中零效果拒绝。

生产源码和包资源未改，仅修正手工 coarse 验收脚本中早于现行回执合同的 mouseUp 阶段断言。独立只读复核确认这两条同样来自本 v3 安装版，不使用源码 SDK 或替换 driver。fixture 均已确认退出；实际授权与完整限制见第三档实测。该增量连同此前 Web／TextEdit／纯读取和安装来源闭合主方案阶段 5。

原件 `cua-docs:ga-installed-sdk-package-20261103-v3.zh-CN.md`。 内容摘要 `a45483513e9b8f24`。

[同月目录](INDEX.md)
