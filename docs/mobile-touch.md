# 手机触摸操作

[English](mobile-touch.en.md) · [Python 接口](../computer_use_engine/__init__.pyi)

一台手机是一个独立的 `Computer`。从 [iOS](../os_adapter/ios/GUIDE.md)、[Android](../os_adapter/android/GUIDE.md) 或 [HarmonyOS](../os_adapter/harmonyos/GUIDE.md) 适配器取得 `phone`，用 `app = phone.app(应用标识)` 选择目标。操作独占该设备的前台。手机不需要桌面窗口编号。

## 选择操作

| 目的 | 写法 |
| --- | --- |
| 点击、滚动指定控件 | `item.click()`、`item.scroll("down", pages=0.3)` |
| 普通长按拖动 | `app.drag(start, end)` |
| 长按 | `app.gesture(item).hold(0.8).perform()` |
| 控制终点，减少惯性 | `app.gesture(start).move_to(end, duration=0.3).hold(0.12).perform()` |
| 快速甩动，保留惯性 | `app.gesture(start).move_to(end, duration=0.15).perform()` |
| 两次触摸之间停顿 | `app.gesture(item).up().hold(0.25).down(item).perform()` |

`scroll("down")` 表示向下阅读，手指通常向上移动。`move_to` 的终点就是手指去的位置。惯性、回弹和吸附由手机系统及应用计算，移动多少像素不能保证恰好改变几个选项。移动极短时控件可能识别成点击。

普通滚动优先使用目标所在的可见滚动区域。嵌套列表中，优先选想操作的内层控件。需要控制手势竞争时，可以用第一段移动明确起始方向。自动规划尽量避开系统边缘，明确给出的触点保留原位置。通知中心、系统返回等边缘手势受机型、系统设置和应用影响。

## 坐标与轨迹

`app.gesture()` 可以混用当前应用的元素和同一张已交付截图上的像素点。先读取图片，再按图片内容确定点位。以下坐标仅示意，使用前按实际图片调整。

```python
view = app.read(view="both")
start, corner, end = (400, 780), (400, 550), (520, 430)
g = app.gesture(start)
g.hold(0.6)
g.move_to(corner, duration=0.32)
g.move_to(end, duration=0.18)
result = g.hold(0.12).perform()

if result.observation is not None:
    print(result.observation.text)
```

`phone.gesture()` 属于直接设备输入。裸坐标在 iOS 上用屏幕逻辑点，在 Android、HarmonyOS 上用设备像素。设备截图上的点用 `phone.point((x, y))` 保留映射。关闭 `allow_global_input` 后，仍可在应用内用 `app.gesture()`。屏幕旋转、折叠展开、输入法弹出或应用跳转可能改变布局，应重新观察再选点。

## 多指

每根手指从同一个零点独立计时，默认操作手指 0。时长单位为秒。`gesture(start)` 等价于 `gesture().down(start)`。下面两根手指同时按下并向外移动。

```python
view = app.read(view="image")
g = app.gesture()
g.finger(0).down((320, 520)).move_to((180, 520), duration=0.4)
g.finger(1).down((480, 520)).move_to((620, 520), duration=0.4)
result = g.perform()
```

构建期间设备没有输入。`hold()` 在按下后保持触点，在抬手后只安排下次按下的时间。`perform()` 一次提交整个计划，自动在最后一根手指的有效动作结束时抬起所有仍按住的手指。同一个计划只能提交一次。设备端负责各段时序，无需逐帧经 USB 或 Wi-Fi 发送移动指令。普通轻点、双击优先用现有点击接口。桌面端的 `begin_drag()` 仍按原来的实时方式工作。

## 判断结果

- `dispatched` 表示派发。应用操作尽量在回执中附上最新观察。全局手势后用 `phone.read()` 看实际前台，避免为了确认跳转重新打开原应用。
- 手势后按触点附近的内容变化有界等待。回执提示仍在运动、没有附带观察，或目标只在画面中可见时，先读取最新状态。不要按旧值连续发送相同动作。
- iOS 在甩动后的首次观察中可由 WDA 在设备内存中取帧，比较触点附近的画面。用于判断运动的帧不保存，也不发回主机。取帧不可用时继续按无障碍信息观察。
- 滚动后按当前内容重新选择虚拟列表行。后端能根据可见的记录标识识别复用，缺少标识时无法保证推断出业务对象已经改变。
- 编辑文字优先用 `field.type_text(...)`。键盘出现后可继续使用同一编辑器，键盘上的候选词、发送键等需按当前界面选择。输入法联想和纠错的实际结果要以回读为准。
- 锁屏需由用户解锁。遇到权限弹窗、手动接管或外部跳转先确认前台。若错误的 `effect` 为 `partial` 或 `possible`，先检查已发生的效果。连接失效时重新连接并观察，避免重复提交。

## 平台边界

| 平台 | 时序和限制 |
| --- | --- |
| Android | Instrumentation 在设备上调度 `MotionEvent`，可错开按下和抬起。ADB 连接中断时尝试取消仍活动的触点。需重新构建或更新此前安装的测试驱动。 |
| iOS | 使用配套 WebDriverAgent。iOS 26.5 上，交叠触摸中途新增触点会产生意外点击，因此这种计划在派发前被拒绝。可同时按下后让一指先停留，两指分别抬起。分开的接触组受 XCTest 调度影响，短间隔可能被拉长。已经交给 XCTest 的动作可能在宿主取消后继续完成。 |
| HarmonyOS | 直线可用 `uinput`，复杂计划使用临时 ARM64 UITest 扩展。7.x 多指矩阵要求同组一起按下和抬起，组内可以不同步移动，也可以连续安排多组。已进入系统的矩阵动作不能保证立即中断。 |

为了跨平台执行，优先安排各指同步按下、同步抬起。手机触摸没有自动映射成右键或悬停。

按最后一个触点抬起的时间计算，单次计划需短于对应驱动的命令时限。当前 iOS 为 30 秒，Android 为 25 秒，HarmonyOS 为 20 秒。若调用方设置了更短的截止时间，计划还需短于调用剩余时间。实际耗时还包括准备、系统调度和结果观察。模拟器和真机支持范围见[设计与验证记录](design/mobile-touch.md)。
