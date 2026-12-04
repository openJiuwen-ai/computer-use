# macOS 桌面连接器

在本机用户 A 的菜单栏显示纸飞机，由一个独立进程持有通往本机用户 B 的屏幕共享连接。点击「查看桌面」可以在同一条连接上查看 B 的实时画面。收起或关闭预览会停止请求画面。「断开并退出」会释放连接并移除图标，B 的账号登录状态由 macOS 管理。

## 安装与首次配置

1. 在本机创建 B 的账号，启用系统「屏幕共享」，允许 B 访问。先完成 B 的账号初始化，再回到 A 的图形登录会话。连接器使用系统的虚拟登录选项。
2. 在本目录用 Xcode 命令行工具构建。长期使用时选择固定的代码签名身份，使更新后的程序继续使用 A 钥匙串中的同一个凭据。

下文用 `Jiuwen-CUA` 举例。执行命令时请使用 B 的实际账号短名称。

```sh
CONNECTOR_SIGN_IDENTITY='Apple Development: 你的签名身份' ./build.sh
mkdir -p "$HOME/Applications"
ditto '.build/Desktop Connector.app' "$HOME/Applications/Desktop Connector.app"
ctl="$HOME/Applications/Desktop Connector.app/Contents/MacOS/DesktopConnector"
"$ctl" configure Jiuwen-CUA
```

只在配置窗口输入 B 的密码。它保存在 A 的登录钥匙串中，服务名为 `org.openjiuwen.ScreenSharingConnector`，账号为 B 的短名称。密码变更后重新配置。更新应用时先断开现有实例。开发者可省略签名变量进行临时签名构建，跨版本使用钥匙串时请保持原签名身份。

## 调用接口

调用程序在 A 的图形登录会话下执行命令。成功时 `connect`、`status` 和 `disconnect` 向标准输出写一行 JSON。失败时退出码为 1，标准错误中包含 JSON 的 `error` 字段。

| 命令 | 行为 |
| --- | --- |
| `"$ctl" connect Jiuwen-CUA` | 后台启动菜单栏进程，等到系统确认 B 的独立登录后返回 `connected`、`account`、`pid` 和 `connectionID`。并发请求复用同一个连接，已有其他账号的连接时返回错误。 |
| `"$ctl" status` | 读取当前状态，空闲时返回 `{"state":"disconnected"}`。无响应的进程可由 `unresponsive` 和连接 ID 识别。 |
| `"$ctl" disconnect UUID` | 传入该连接的 `connectionID`。等待匹配的进程退出，无响应时核实进程身份后强制结束。重复关闭已断开的连接可安全返回，过期 ID 无法关闭后建的连接。 |

`connect` 等待启动或登录失败时会回收本次启动的实例。如果复用的是已有连接，等待失败后它仍由原菜单栏进程持有。已知实例 ID 时，错误 JSON 会带上 `connectionID`。如果系统未能确认清理完成，`error` 会说明原因，调用方可用这个 ID 重试 `disconnect`。

启动一次即可跨调用使用。调用端退出后，用户仍能在菜单栏查看和关闭连接。菜单栏进程终止时，macOS 回收其套接字和控制端口。A 登录后，调用方可以再次执行 `connect` 建立连接。

## 独立部署与兼容范围

连接器直接通过回环地址连接本机系统的屏幕共享服务，先核实已建立连接的系统对端，再用 B 的钥匙串凭据认证并请求虚拟桌面。预览只读取像素，鼠标、键盘与剪贴板不会传给 B。控制接口使用当前用户登录会话内的 Mach 端口。没有常驻的辅助进程或定时重连任务。

预览窗口展开时，当前版本通过本机回环接收原始像素，高分辨率或画面频繁变化会增加流量。最小化或关闭窗口后，连接器取消画面订阅并释放预览缓存。

构建目标为 macOS 14 及以上，Apple silicon 上已实测 macOS 26.6.1。Apple 虚拟登录扩展和 Security 框架中的 `SecDH` 符号随系统提供，后者没有包含在当前公开 SDK 头文件内。其他系统版本需实机验证。[Apple 的 SecDH 源码](https://github.com/apple-oss-distributions/Security/blob/main/OSX/sec/Security/SecDH.h)

在 macOS 26.6.1 上，B 已登录时可以断开后重新连接。B 正常注销、系统只剩 A 登录时，在 A 执行一次 `connect` 也能使用钥匙串凭据登录 B。实测约 2.9 秒返回 `connected`，B 获得新的图形登录会话，A 始终位于物理控制台。整机重启后的首次连接仍待验证。

如果其他程序需要操作 B 的应用，请在 B 的图形会话中为该程序授予所需的辅助功能或屏幕录制权限。多个调用方可以复用同一个 `connectionID`。单个调用方退出时只释放自己的资源，显式执行 `disconnect` 会关闭这条共用的屏幕共享连接。

## 验证

```sh
swift test
python3 Tests/verify_lifecycle.py "$ctl" Jiuwen-CUA
```

实机脚本从连接器已断开的状态开始，使用已配置的 B 凭据，对测试实例执行并发连接、进程终止、无响应清理与过期 ID 检查，最后释放连接。
