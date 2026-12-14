# Build Computer Use from source on Linux

[Other platforms](../build-from-source.en.md) | [简体中文](linux.md)

These steps apply to glibc Linux on x86_64 or ARM64. A complete wheel contains the Linux driver and the Rust accessibility read extension. Check build dependencies and desktop runtime requirements separately.

## 1. Prepare the build environment

Install Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), and [Rustup](https://rustup.rs/). The build selects the Rust version in [`rust-toolchain.toml`](../../computer_use_engine/interaction/read/accessibility/rust-toolchain.toml) and installs it if needed. Your global Rust default stays the same.

The following commands use Debian 13. On other distributions, install the equivalent compiler, PyGObject, AT-SPI 2, X11, and xkbcommon packages.

```sh
sudo apt update
sudo apt install build-essential python3-gi python3-venv at-spi2-core \
  gir1.2-atspi-2.0 libx11-6 libxkbcommon0 gir1.2-gdkpixbuf-2.0 librsvg2-common
```

The X11 agent pointer uses GdkPixbuf and librsvg to load the artwork and X Shape 1.1 to let clicks pass through. A compositor enables the translucent halo. Without one, the driver draws just the shaped glyph. Missing display dependencies disable only the marker. Mouse input continues to work.

Linux uses two Python environments.

| Use | Python interpreter |
| --- | --- |
| Build, install, and run the SDK | These steps use standard CPython 3.12. The SDK and MCP support 3.11–3.15, and DeepAgent supports 3.11–3.13. The same `cp311-abi3` wheel supports these standard CPython versions on a matching platform and architecture. |
| Run the desktop driver | The driver prefers `/usr/bin/python3`. Use system CPython 3.11–3.14 with PyGObject and AT-SPI to match the pinned Pillow binary wheels. [Driver lockfile](../../os_adapter/linux/requirements.lock) · [Pillow 11.3.0 files](https://pypi.org/project/Pillow/11.3.0/#files) |

```sh
git --version
uv --version
rustup --version
/usr/bin/python3 -c "import sys, gi; gi.require_version('Atspi', '2.0'); from gi.repository import Atspi; print(sys.version.split()[0], Atspi.Accessible.__name__)"
uv python install 3.12
```

The AT-SPI check should print the system Python version and `Accessible`. To use a different system Python for the driver, run the check with that interpreter and set `COMPUTER_USE_PYTHON` to its absolute path. Keep the setting at build time and runtime. The driver requires the same Python ABI used when packaging the wheel.

## 2. Build the wheel

The first build downloads dependencies and pinned Unicode data. If you already cloned the repository, start at `uv venv` in its root directory.

```sh
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv venv --python 3.12 .build/venv
uv pip install --python .build/venv --group build -r pyproject.toml "pip>=23.1"
uv run --no-project --python .build/venv python -m build --wheel --no-isolation
```

Find the wheel in `dist/`. A complete wheel ends in `cp311-abi3-linux_x86_64.whl` or `cp311-abi3-linux_aarch64.whl`. Source wheels tagged `linux_*` target the local build environment. For official distribution, follow [release packaging](../../PACKAGING.md).

Both the platform driver and the Rust extension must build successfully. On failure, the build log reports the error and the build environment. See [Troubleshooting](#troubleshooting).

## 3. Install the wheel

In the repository root, replace `<wheel>` with the filename from step 2, including `.whl`. Then create a runtime environment outside the checkout.

```sh
wheel="$PWD/dist/<wheel>"
mkdir -p ../computer-use-runtime
cd ../computer-use-runtime
uv venv --python 3.12
uv pip install --python .venv "$wheel"
```

For [MCP](../mcp.en.md), replace `"$wheel"` in the install command with `"${wheel}[mcp]"`. For [DeepAgent](../deepagent.en.md), use `"${wheel}[agent]"`. The runtime still needs the system desktop packages from step 1.

## 4. Verify desktop access

Open a terminal in the logged-in, unlocked graphical desktop and enter the runtime directory. The permission check needs the desktop session's display and D-Bus environment. You can build and install a compatible wheel on a headless machine. Verify desktop operations on a target machine with a graphical session.

```sh
.venv/bin/computer-use-permissions
```

Open an app with a window. The first command lists running apps. Replace `APP_ID` in the second with an ID from the list. Expect controls or text from the actual window.

```sh
.venv/bin/python -c "from computer_use import Computer; print([(a.id, a.display_name) for a in Computer().list_apps() if a.is_running])"
.venv/bin/python -c "from computer_use import Computer; print(Computer().app('APP_ID').read(view='tree').text)"
```

X11 sessions support screenshots and simulated mouse and keyboard input. To check capture, change `view='tree'` to `view='both'` and inspect `screenshot` on the result. On Wayland, the SDK can use the accessibility trees and actions exposed by apps. A `"ready":true` status confirms the desktop resources required for observation.

### MCP clients without the desktop environment

Run this command from a terminal in the target desktop and set the MCP client's `command` to the absolute script path it prints. Regenerate the launcher after logging out or changing desktop sessions.

```sh
.venv/bin/computer-use-linux-session
```

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `import gi` or `gi.repository.Atspi` fails | Check PyGObject and AT-SPI with the distribution's Python, then confirm `COMPUTER_USE_PYTHON` points to the same interpreter if set. |
| The build reports `No matching distribution found for Pillow==11.3.0` | Check the driver Python version, architecture, and package index for a binary wheel matching the driver lockfile. |
| `Desktop Python changed` | Restore the driver interpreter used at build time, or rebuild and reinstall the wheel for the current system Python. |
| The desktop is unavailable | Run the permission check from the target graphical desktop and inspect `details`. Check the graphical session, D-Bus, and AT-SPI. |

If the wheel installs but a native component is unavailable, check the installed package from the target desktop session.

```sh
.venv/bin/python -c "from computer_use.paths import installed_backend_unavailable_reason; print(installed_backend_unavailable_reason())"
```

The check prints `None` when the native components and desktop resources are available. If the build fails, check the error and the build environment in the log from step 2. To reinstall a wheel with the same version, add `--reinstall-package openjiuwen-computeruse` to the install command in step 3.

## Local development

Use an editable install from the repository root. Add `--extra mcp` or `--extra agent` to `uv sync` as needed. `computer-use-build` builds the Rust extension and prepares the platform driver.

```sh
uv sync --python 3.12 --no-dev
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

- After editing Python code, restart the host. Rerun `uv sync` if dependencies or entry points change.
- After editing Rust code, rerun `computer-use-build` and restart the host.
- After editing the driver, rerun `computer-use-build` and restart the host.
