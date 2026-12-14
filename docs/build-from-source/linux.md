# 在 Linux 上从源码构建 Computer Use

[其他平台](../build-from-source.md) | [English](linux.en.md)

本指南适用于使用 glibc 的 x86_64 或 ARM64 Linux。完整的 wheel 包含 Linux 驱动和 Rust 无障碍读取扩展。构建依赖与桌面运行条件分开检查。

## 1. 准备环境

安装 Git、[uv](https://docs.astral.sh/uv/getting-started/installation/) 和 [Rustup](https://rustup.rs/)。构建会按 [`rust-toolchain.toml`](../../computer_use_engine/interaction/read/accessibility/rust-toolchain.toml) 选择 Rust 版本，缺少时自动安装。日常使用的全局 Rust 版本保持原设置。

以下系统包以 Debian 13 为例。其他发行版安装对应的编译器、PyGObject、AT-SPI 2、X11 和 xkbcommon 软件包。

```sh
sudo apt update
sudo apt install build-essential python3-gi python3-venv at-spi2-core \
  gir1.2-atspi-2.0 libx11-6 libxkbcommon0 gir1.2-gdkpixbuf-2.0 librsvg2-common
```

X11 的 Agent 光标通过 GdkPixbuf 和 librsvg 加载图形，依赖 X Shape 1.1 的点击穿透能力。开启桌面合成时显示半透明光晕，未开启时只显示轮廓内的图形。缺少这些显示依赖时，驱动会跳过光标绘制，鼠标操作仍可执行。

SDK 和桌面驱动各自使用一个 Python 环境。

| 用途 | 使用的 Python |
| --- | --- |
| 构建、安装和运行 SDK | 下文使用标准 CPython 3.12。SDK 和 MCP 支持 3.11–3.15，DeepAgent 支持 3.11–3.13。同一平台和架构的 `cp311-abi3` wheel 可用于 SDK 和 MCP 支持的标准版 CPython。 |
| 运行桌面驱动 | 优先使用 `/usr/bin/python3`。选用能加载系统 PyGObject 和 AT-SPI 的 CPython 3.11–3.14，以匹配锁定的 Pillow 二进制包。[驱动依赖锁定文件](../../os_adapter/linux/requirements.lock) · [Pillow 11.3.0 发布文件](https://pypi.org/project/Pillow/11.3.0/#files) |

```sh
git --version
uv --version
rustup --version
/usr/bin/python3 -c "import sys, gi; gi.require_version('Atspi', '2.0'); from gi.repository import Atspi; print(sys.version.split()[0], Atspi.Accessible.__name__)"
uv python install 3.12
```

AT-SPI 检查应输出系统 Python 版本以及 `Accessible`。如果驱动需要使用其他系统 Python，先用该解释器运行检查，再通过 `COMPUTER_USE_PYTHON` 指定其绝对路径。构建与运行保持同一设置，驱动 Python 的 ABI 必须与 wheel 打包时相同。

## 2. 构建 wheel

首次构建需要联网下载依赖和固定版本的 Unicode 数据。已克隆仓库时，在仓库根目录从 `uv venv` 开始。

```sh
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv venv --python 3.12 .build/venv
uv pip install --python .build/venv --group build -r pyproject.toml "pip>=23.1"
uv run --no-project --python .build/venv python -m build --wheel --no-isolation
```

产物在 `dist/`。完整 wheel 文件名以 `cp311-abi3-linux_x86_64.whl` 或 `cp311-abi3-linux_aarch64.whl` 结尾。带 `linux_*` 标签的源码 wheel 面向本机构建环境。需要组装正式发布包时，按[发布组包](../../PACKAGING.md)操作。

平台驱动和 Rust 扩展均需构建成功。构建失败时，日志会显示原因和构建环境，详见[常见故障](#常见故障)。

## 3. 安装 wheel

在仓库根目录把 `<wheel>` 换成第 2 步实际生成的文件名（含 `.whl`）。随后在仓库外创建运行环境。

```sh
wheel="$PWD/dist/<wheel>"
mkdir -p ../computer-use-runtime
cd ../computer-use-runtime
uv venv --python 3.12
uv pip install --python .venv "$wheel"
```

接入 [MCP](../mcp.md) 时把安装命令中的 `"$wheel"` 换成 `"${wheel}[mcp]"`。使用 [DeepAgent](../deepagent.md) 时选 `"${wheel}[agent]"`。运行端仍需第 1 步的系统桌面依赖。

## 4. 验证桌面访问

在已登录、解锁的图形桌面上打开终端，进入运行目录。权限检查需要图形会话的显示和 D-Bus 环境。无桌面的机器可以构建和安装符合本机条件的 wheel。桌面操作需要在有图形会话的目标机上验证。

```sh
.venv/bin/computer-use-permissions
```

打开一个有窗口的应用。先列出运行中的应用，再用输出中的应用 ID 替换 `APP_ID`。第二条命令应输出窗口里的控件或文字。

```sh
.venv/bin/python -c "from computer_use import Computer; print([(a.id, a.display_name) for a in Computer().list_apps() if a.is_running])"
.venv/bin/python -c "from computer_use import Computer; print(Computer().app('APP_ID').read(view='tree').text)"
```

X11 会话支持截图和模拟键鼠输入。可将第二条的 `view='tree'` 改为 `view='both'`，检查返回结果的 `screenshot`。Wayland 下可读取应用公开的无障碍树并执行无障碍动作，`"ready":true` 表示观察所需的桌面资源已就绪。

### MCP 客户端未继承桌面环境

从目标桌面的终端运行以下命令，把输出的脚本绝对路径填入 MCP 客户端的 `command`。注销或更换桌面会话后重新生成。

```sh
.venv/bin/computer-use-linux-session
```

## 常见故障

| 现象 | 处理 |
| --- | --- |
| `import gi` 或 `gi.repository.Atspi` 失败 | 使用发行版的 Python 检查 PyGObject 和 AT-SPI 包，再确认 `COMPUTER_USE_PYTHON` 指向同一个解释器。 |
| 构建日志报 `No matching distribution found for Pillow==11.3.0` | 检查驱动 Python 的版本、架构和软件包索引，确认能下载依赖锁定文件指定的二进制包。 |
| `Desktop Python changed` | 恢复构建时使用的驱动 Python，或按当前系统 Python 重建并重装 wheel。 |
| `Linux 桌面未就绪` | 在目标图形桌面的终端运行权限检查，查看输出中的 `details`。重点检查图形会话、D-Bus 和 AT-SPI。 |

如果已安装的 wheel 提示原生组件不可用，在目标图形会话中运行以下命令。

```sh
.venv/bin/python -c "from computer_use.paths import installed_backend_unavailable_reason; print(installed_backend_unavailable_reason())"
```

原生组件和桌面资源可用时输出 `None`。构建失败时，查看第 2 步日志中的错误及构建环境。重装同一版本时，在第 3 步的安装命令中加 `--reinstall-package openjiuwen-computeruse`。

## 本地开发

在仓库根目录用 editable 安装调试源码。按需在 `uv sync` 后加 `--extra mcp` 或 `--extra agent`。`computer-use-build` 会构建 Rust 扩展并准备平台驱动。

```sh
uv sync --python 3.12 --no-dev
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

- 修改 Python 后重启宿主。修改依赖或入口时重跑 `uv sync`。
- 修改 Rust 后重跑 `computer-use-build`，再重启宿主。
- 修改驱动后重跑 `computer-use-build`，再重启宿主。
