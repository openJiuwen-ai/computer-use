# Android 手机后端

每台专用 Android 设备对应一个同步的 `Computer` 实例。按 ADB 序列号选设备。App、Element、截图和输入都走 SDK 现有执行管线，Android 独占当前显示屏。调用应用方法会按需将应用切到前台。

## 安装

需要 Python 3.11 或更新版本，以及已解锁、允许此电脑使用 ADB 的测试设备。先用 `adb devices -l` 确认目标状态为 `device`。请只使用允许测试的设备，应用启动、点击、键盘、返回和 Home 都会直接影响前台。

驱动是仅供测试的 Android Instrumentation。默认首次连接在本机用 Android SDK 和 JDK 编译、签名并通过 ADB 安装。准备 JDK 17 或更新版本，Android SDK Platform 33 或更新版本，以及包含 aapt2、d8、zipalign 和 apksigner 的 Build Tools。设置 `ANDROID_HOME` 和 `JAVA_HOME`，将 platform-tools 加入 PATH。本次验证使用 API 33 和 Build Tools 35.0.0。应用清单的最低 API 为 28，其他系统版本和厂商机型仍需实测。

在项目根目录安装同一工作树的 SDK 和适配包。后续使用该虚拟环境或 `uv run --no-sync`，避免重新同步时移除单独安装的包。

```sh
uv sync
uv pip install --no-deps -e ./os_adapter/android
adb devices -l
export ANDROID_SERIAL=emulator-5554
```

```python
import os
import computer_use_android as android

with android.connect(os.environ["ANDROID_SERIAL"]) as phone:
    phone.list_apps()
    settings = phone.app("com.android.settings")
    settings.read(full=True)
    settings.read(view="both")
    android.swipe(phone, "up")
    android.go_back(phone)
    android.show_home_screen(phone)
```

使用多台手机时，每个序列号分别调用一次 `android.connect`。不要传递其他会话的 Element、截图点或编号。单机进程间锁防止同一账号重复占用同一序列号。其他控制主机仍应与调用者约定独占使用，避免多个自动化框架同时抢占 UiAutomation。

## 观察和输入

- `phone.read()` 观察当前屏幕，默认包含截图和树。`app.read()` 按需置前并读取该应用，默认返回树。`full=True` 输出更多容器、资源 ID 和屏幕矩形。使用 `view="image"` 或 `view="both"` 获取图片。无障碍树不完整时仍可观察屏幕和操作坐标。
- 使用应用名或包名选择 App。同名应用请指定包名。调用 `phone.list_apps()` 会刷新本次会话的应用目录。
- `app.element("Save").click()` 按名字查找，`app.element(12)` 复用此会话中已观察的编号。`app.element([{"role": "textField", "identifier": "example.app:id/query"}])` 可按路径和属性查找。元素值、焦点或位置变化后仍使用原对象。表单重建后应读取新树。
- `field.type_text("上海", replace=True)` 替换指定编辑框的内容。`field.type_text("!")` 在选区或光标处写入。`app.type_text("abc")` 需要目标应用有当前编辑框。`phone.type_text` 和 `phone.press_key` 使用设备当前接收者。键盘弹出期间可以等待同一个编辑框重新可见，焦点转到另一个编辑框时停止定向写入。
- `app.click(at=(x, y))`、`app.scroll("down", at=(x, y))` 和 `app.drag(start, end)` 绑定已交付的应用截图，使用该图片的像素。`phone.click(at=(x, y))` 和 `phone.drag(start, end)` 直接使用当前屏幕坐标。MCP 调整过图片大小时可用 `phone.point((x, y))` 创建截图点，再调用 `phone.click(target=point)`。
- `android.swipe(phone, "up")` 表示手指向上划。`scroll("down", ...)` 表示浏览下方内容。使用 `android.go_back` 可以按下系统返回键，包括收起键盘。`android.show_home_screen` 返回主屏幕。直接设备输入受宿主的全局输入开关约束。
- 写入结果中的 `dispatched` 只表示平台接受了操作。应用跳转后，写后观察可能不可用。此时用 `phone.read()` 确认当前画面。不要自动重发可能已经生效的动作。

Android 后端没有后台操作、桌面窗口、菜单栏或持续按住鼠标的能力。不会自动绕过提示、关闭弹窗或推断被遮挡位置。需要用户决策的系统界面可由 Agent 读取屏幕后继续处理。输入受 Android 的权限、安全窗口和编辑器本身支持的动作限制。

## 触摸与亮屏

[通用触摸操作](../../docs/mobile-touch.md)支持长按、分段移动、停留和多指。`app.gesture()` 使用元素或已交付的图片像素，`phone.gesture()` 的裸坐标是屏幕物理像素。设备端按单调时钟发送触摸事件。使用自备 APK 时需以当前版本重新构建。

`allow_global_input=False` 禁止直接设备输入，包括 `phone.gesture()` 和系统手势。`app.gesture()` 和其他 App、Element 操作仍可在手机前台执行。

项目 Agent 默认在活动期间保亮。独立脚本可用 `android.connect(serial, keep_awake=True)` 保持到连接关闭，也可指定 `False` 关闭。测试驱动使用 Android 的 `WAKE_LOCK`，结束时释放，不会解锁手机。

## 构建和远程设备

驱动和仅用于测试签名的本地密钥位于 `~/.cache/computer-use/android/`。密钥不应随 wheel、日志或评测包发布。相同 APK 会复用。已安装的同名包若签名不同，系统会拒绝直接覆盖，SDK 会保留原错误。结束会话会释放连接，驱动和被测应用正常保留。

已构建的 APK 可通过 `android.connect(serial, apk=...)` 或 `COMPUTER_USE_ANDROID_APK` 指定。目标主机仍需可用的 ADB。若使用远端 ADB，先在设备所在主机启动受信任的本地服务，通过受保护的隧道将其转发到本机回环地址，再设置 `ADB_SERVER_SOCKET=tcp:127.0.0.1:15037`。不要把 ADB 服务直接暴露到网络。客户端直接通过同一 ADB 服务连接设备端会话，退出不遗留临时端口映射。

## 验证

```sh
.venv/bin/python -m pytest -q -o addopts= os_adapter/android/tests
CUA_ANDROID_TEST_SERIAL="$ANDROID_SERIAL" .venv/bin/python -m pytest -q -o addopts= os_adapter/android/tests/test_emulator.py
```

第一条命令在没有指定模拟器时仅运行单元测试。第二条只应在专用、已启动的测试模拟器运行，会安装并卸载 `org.openjiuwen.androidfixture`。设备用例按 1080 × 2400、420 dpi 的竖屏环境验证。测试包含模拟调度延迟、屏幕休眠与唤醒、临时调整显示密度、软键盘及过渡动画设置。相关设置由用例在结束时恢复。仅运行滚轮、抬手惯性和启动坐标的对照测试可在第二条命令末尾追加 `-k 'wheel_scroll or same_trajectory or launch_transition'`。

可选的 `test_webview.py` 需要另设 `CUA_ANDROID_WEBVIEW_SERIAL`，并在独立开发模拟器上准备 V3 的 OpenFood 和 OpenNavigation 应用。测试会重启这些应用并改动搜索框。不得在正式计分设备上并发运行这些测试。

双设备验证需要另外启动一台没有安装该测试应用的专用模拟器。以下序列号仅作示例。测试在两台设备的同名控件写入不同内容，检查跨设备元素和截图点会被拒绝，再确认关闭其中一台的会话不会影响另一台。

```sh
CUA_ANDROID_TEST_SERIAL=emulator-5554 CUA_ANDROID_SECOND_SERIAL=emulator-5556 \
    .venv/bin/python -m pytest -q -o addopts= os_adapter/android/tests/test_emulator.py -k two_devices
```
