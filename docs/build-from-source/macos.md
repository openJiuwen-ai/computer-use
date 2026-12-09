# 在 macOS 上从源码构建 Computer Use

[其他平台](../build-from-source.md) | [English](macos.en.md)

在目标 Mac 上构建并安装 wheel。完整的 wheel 包含 `Jiuwen CUA.app` 和 Rust 无障碍读取扩展。

## 1. 准备环境

- 使用 macOS 14 或以上版本。Apple 芯片使用 ARM64 的 Python 和 Rust，Intel Mac 使用 x86_64。两种架构各自构建。
- 安装 Git、[uv](https://docs.astral.sh/uv/getting-started/installation/) 和 [Rustup](https://rustup.rs/)。构建会按 [`rust-toolchain.toml`](../../computer_use_engine/interaction/read/accessibility/rust-toolchain.toml) 选择 Rust 版本，缺少时自动安装。
- 安装带 Swift 6 或更高版本的 Xcode 或 Command Line Tools。构建还需要 macOS SDK、链接器和 `codesign`。[Apple 安装说明](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools)
- 下文使用标准 CPython 3.12。SDK 和 MCP 支持 3.11–3.15，DeepAgent 支持 3.11–3.13。同一平台和架构的 `cp311-abi3` wheel 可用于 SDK 和 MCP 支持的标准版 CPython。

在终端运行以下命令，确认当前使用的开发工具。

```sh
git --version
uv --version
rustup --version
uname -m
xcode-select -p
swift --version
xcrun --sdk macosx --show-sdk-path
uv python install 3.12
```

## 2. 构建 wheel

首次构建需要联网下载 Python 和 Rust 依赖及固定版本的 Unicode 数据。已克隆仓库时，在仓库根目录从 `uv venv` 开始。

```sh
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv venv --python 3.12 .build/venv
uv pip install --python .build/venv --group build -r pyproject.toml
uv run --no-project --python .build/venv python -m build --wheel --no-isolation
```

产物在 `dist/`。完整 wheel 文件名以 `cp311-abi3-macosx_14_0_arm64.whl` 或 `cp311-abi3-macosx_14_0_x86_64.whl` 结尾。原生组件构建失败时仍可能生成可安装的降级 wheel。遇到 `native_build_failed` 时按[常见故障](#常见故障)排查。

## 3. 安装 wheel

在仓库根目录设置 wheel 的绝对路径，把 `<wheel>` 换成第 2 步实际生成的文件名（含 `.whl`）。随后在仓库外创建运行环境。

```sh
wheel="$PWD/dist/<wheel>"
mkdir -p ../computer-use-runtime
cd ../computer-use-runtime
uv venv --python 3.12
uv pip install --python .venv "$wheel"
```

接入 [MCP](../mcp.md) 时把安装命令中的 `"$wheel"` 换成 `"${wheel}[mcp]"`。使用 [DeepAgent](../deepagent.md) 时选 `"${wheel}[agent]"`。

## 4. 授权并验证

在已登录、解锁的目标桌面中打开终端，进入运行目录并执行权限检查。

```sh
.venv/bin/computer-use-permissions
```

缺少权限时，用下面的命令打开系统设置和 **Jiuwen CUA** 授权引导。

```sh
.venv/bin/computer-use-permissions --request
```

1. 在「隐私与安全性」中为 **Jiuwen CUA** 打开辅助功能和屏幕录制。
2. 如果列表里没有该应用，将引导里的 App 拖入列表。拖拽不可用时，点「复制应用路径」，在系统设置里点击「＋」，按 ⇧⌘G 粘贴路径并打开，再开启开关。
3. 如果 macOS 要求退出并重开应用，按系统提示操作，再运行一次权限检查。

打开一个有窗口的应用，例如计算器。先列出运行中的应用，再用输出中的应用 ID 替换 `APP_ID`。第二条命令应输出窗口里的控件或文字，以及非零截图字节数。

```sh
.venv/bin/python -c "from computer_use import Computer; print([(a.id, a.display_name) for a in Computer().list_apps() if a.is_running])"
.venv/bin/python -c "from computer_use import Computer; o = Computer().app('APP_ID').read(view='both'); print(o.text); print(len(o.screenshot or b''))"
```

## 常见故障

| 现象 | 处理 |
| --- | --- |
| `Computer Use driver unavailable (native_build_failed)` 或 `Jiuwen CUA 尚未构建` | 查看构建日志中驱动警告前的错误。检查 `swift --version`、macOS SDK 和签名错误，修复后从源码目录重新构建 wheel。 |
| `Rust accessibility engine unavailable (native_build_failed)` | 查看警告前的 Rustup 或 Cargo 错误。检查当前终端是否能运行 `rustup`、依赖是否下载成功，以及 Python、Rust 与目标 wheel 的架构是否匹配。 |
| wheel 能安装，权限检查或读取仍然失败 | 确认命令在仓库外的运行环境执行，并用下方命令检查已安装包。如果返回 `native_build_failed`，安装的是降级 wheel，需要修复构建并重新安装。 |

```sh
.venv/bin/python -c "from computer_use.paths import installed_backend_unavailable_reason; print(installed_backend_unavailable_reason())"
```

原生组件可用时输出 `None`。重装同一版本的 wheel 时，在第 3 步的安装命令中加上 `--reinstall-package openjiuwen-computeruse`。

## 本地开发

在仓库根目录用 editable 安装调试源码。按需在 `uv sync` 后加 `--extra mcp` 或 `--extra agent`。

```sh
uv sync --python 3.12 --no-dev
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions --request
```

- 修改 Python 后重启宿主。修改依赖或入口时重跑 `uv sync`。
- 修改 Rust 后，给原 `uv sync` 命令加 `--reinstall-package openjiuwen-computeruse`，再重启宿主。
- 修改 Swift 后重跑 `computer-use-build`，再重启宿主。

### 复用本机开发签名

经常重建 `Jiuwen CUA.app` 时，可在 Xcode 的「设置 → Apple 账户 → 管理证书」创建 **Apple Development** 身份。执行 `security find-identity -v -p codesigning`，把选中的 40 位指纹单独一行保存到 `~/.computer-use/macos-signing-identity`。同一身份签名的后续构建通常能沿用已有授权。

`CUA_MACOS_SIGN_IDENTITY` 可覆盖本机设置。未配置或显式设为 `-` 时使用临时签名。证书更新后同步替换指纹。正式发布签名见[发布组包](../../PACKAGING.md)。

### 使用开发宿主的权限

在已获辅助功能和屏幕录制权限的终端中设置环境变量，然后构建 Debug 驱动。启动 SDK 或 MCP 的宿主也需要继承该变量。

```sh
export COMPUTER_USE_MACOS_DRIVER=parent
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

开发产物在 `os_adapter/macos/.build/parent/computer-use-driver`。用 `unset COMPUTER_USE_MACOS_DRIVER` 切回默认的独立 App，验证正式 wheel 使用的授权方式和系统窗口共享选择器。

### 由宿主预选取像窗口

macOS 15.2 或更新版本支持由 Python 宿主在任务开始前准备指定窗口。宿主在同一桌面会话取得按顺序排列的 `(WID, PID)` 列表，然后让用户在系统选择器中逐个确认。准备和任务使用同一个 `Computer`。

```python
from computer_use import Computer
from computer_use.native.macos_app import prepare_window_sharing


def run_with_selected_windows(windows, run_task):
    with Computer(allow_global_input=False) as computer:
        prepare_window_sharing(computer, windows, timeout=120)
        return run_task(computer)
```

选错窗口、取消或超时会结束准备。授权随驱动会话结束，下一次任务可用新的 `Computer` 重新准备。
