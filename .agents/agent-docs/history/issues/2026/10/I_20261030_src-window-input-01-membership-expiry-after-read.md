---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/WINDOW-INPUT-01-membership-expiry-after-read.md"]
---

# WINDOW-INPUT-01：窗口坐标点击在目录刷新后被membership校验拒绝

原始问题快照 `WINDOW-INPUT-01-membership-expiry-after-read`。日期 2026-10-30 采用原件引用的最早有日期批次。

## 来源所载现象

root 核对 8f957/driver8583/manifest956f/3154 的真实作业完整原日志 SHA 4f22573243c6ff8638c151e3a87589b4cef2fdd1663f29333f1c9f1e94cf2c4f（3,388,568B）及实际 Window/Desktop PNG。首个 Window.read(both) 内部父窗914采两次、真实 child922单独66×20采图一次，最终窗口1+2稳定；SCStream start仅914/922，没有继续增长。

唯一原 Window.click(180,130) 到达真实原生边界：初始命中cover915，必要原生准备后命中target914，只发一组 HID[5,1,2]；独立效果计数target1/cover0/guard0。cleanup complete、pending空，fixture正常退出、reset/bridge关闭/fullseal/noSDK。root相关47 tests/74subtests和429架构文档检查通过。


## 定位或复核

已定位为项目读取阶段缺陷：首次 Window capture 启动真实 SCStream 共享 UI，新增已关联非模态子窗；后续目录刷新保留了该事实，但原图仍来自旧范围。原 membership guard 的拒绝有依据，不能以放宽输入 guard 修复。原 A 没有进入原生点击，因此不算 ac2 点准备分支的失败基线。

机制候选已集成 b69146ce，合同澄清 8f95778b：读取后经原状态 Owner 复核，范围改变最多完整补采一轮；真实成员各自采图并保留原绑定，持续变化明确 incomplete。未知归属与 partial 目录不自动取消已确认窗口的合法坐标映射。SCStream 提示、停止能力、child capture 设置及原 membership 比较算法保留。


来源 `cua_issues:historical/source-records/cua-dataset/WINDOW-INPUT-01-membership-expiry-after-read.md`。

[同月目录](INDEX.md)
