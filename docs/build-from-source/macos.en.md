# Build Computer Use from source on macOS

[Other platforms](../build-from-source.en.md) | [简体中文](macos.md)

Build and install the wheel on the target Mac. A complete wheel includes `Jiuwen CUA.app` and the Rust accessibility read extension.

## 1. Prepare the build environment

- Use macOS 14 or later. On Apple silicon, use ARM64 Python and Rust. On Intel Macs, use x86_64. Build a separate wheel for each architecture.
- Install Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), and [Rustup](https://rustup.rs/). The build selects the Rust version in [`rust-toolchain.toml`](../../computer_use_engine/interaction/read/accessibility/rust-toolchain.toml) and installs it if needed. Your global Rust default stays the same.
- Install Xcode or Command Line Tools with Swift 6 or later, the macOS SDK, the linker, and `codesign`. [Apple installation instructions](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools)
- These steps use standard CPython 3.12. The SDK and MCP support 3.11–3.15, and DeepAgent supports 3.11–3.13. Use the same Python minor version to build and install the wheel.

Check the active developer tools in your terminal.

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

## 2. Build the wheel

The first build downloads Python and Rust dependencies and pinned Unicode data. If you already cloned the repository, start at `uv venv` in its root directory.

```sh
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv venv --python 3.12 .build/venv
uv pip install --python .build/venv --group build -r pyproject.toml
uv run --no-project --python .build/venv python -m build --wheel --no-isolation
```

Find the wheel in `dist/`. For CPython 3.12, the complete wheel ends in `cp312-cp312-macosx_14_0_arm64.whl` or `cp312-cp312-macosx_14_0_x86_64.whl`. A failed native build can still produce an installable wheel with limited functionality. If the log reports `native_build_failed`, see [Troubleshooting](#troubleshooting).

## 3. Install the wheel

In the repository root, replace `<wheel>` with the filename from step 2, including `.whl`. Then create a runtime environment outside the checkout.

```sh
wheel="$PWD/dist/<wheel>"
mkdir -p ../computer-use-runtime
cd ../computer-use-runtime
uv venv --python 3.12
uv pip install --python .venv "$wheel"
```

For [MCP](../mcp.en.md), replace `"$wheel"` in the install command with `"${wheel}[mcp]"`. For [DeepAgent](../deepagent.en.md), use `"${wheel}[agent]"`.

## 4. Grant permissions and verify

Sign in to the target Mac, unlock its desktop, and open the runtime directory in a terminal. Check permissions.

```sh
.venv/bin/computer-use-permissions
```

If permissions are missing, open System Settings and the **Jiuwen CUA** permission guide.

```sh
.venv/bin/computer-use-permissions --request
```

1. In Privacy & Security, give **Jiuwen CUA** Accessibility and Screen Recording access.
2. If the app is absent, drag it from the guide into the list. If dragging is unavailable, click **Copy App Path**, click **+** in System Settings, press **Shift-Command-G**, paste the path, and open the app. Then enable the switch.
3. If macOS asks you to quit and reopen the app, follow the prompt and run the permission check again.

Open an app with a window, such as Calculator. The first command lists running apps. Replace `APP_ID` in the second with an ID from the list. Expect controls or text from the window and a nonzero screenshot byte count.

```sh
.venv/bin/python -c "from computer_use import Computer; print([(a.id, a.display_name) for a in Computer().list_apps() if a.is_running])"
.venv/bin/python -c "from computer_use import Computer; o = Computer().app('APP_ID').read(view='both'); print(o.text); print(len(o.screenshot or b''))"
```

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `Computer Use driver unavailable (native_build_failed)` or a message that Jiuwen CUA has not been built | Read the error above the driver warning in the build log. Check `swift --version`, the macOS SDK, and any signing errors. Fix the cause and rebuild the wheel from the checkout. |
| `Rust accessibility engine unavailable (native_build_failed)` | Read the Rustup or Cargo error above the warning. Check that the current terminal can run `rustup`, the dependencies downloaded, and the Python and Rust architectures match the target wheel. |
| The wheel installs, but the permission check or window read fails | Run the check below from the runtime environment outside the checkout. If it returns `native_build_failed`, fix the build and replace the wheel that omitted the failed native component. |

```sh
.venv/bin/python -c "from computer_use.paths import installed_backend_unavailable_reason; print(installed_backend_unavailable_reason())"
```

The check prints `None` when the native components are available. To reinstall a wheel with the same version, add `--reinstall-package openjiuwen-computeruse` to the install command in step 3.

## Local development

Use an editable install from the repository root. Add `--extra mcp` or `--extra agent` to `uv sync` as needed.

```sh
uv sync --python 3.12 --no-dev
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions --request
```

- After editing Python code, restart the host. Rerun `uv sync` if dependencies or entry points change.
- After editing Rust code or changing the Python minor version, add `--reinstall-package openjiuwen-computeruse` to the original `uv sync` command and restart the host.
- After editing Swift code, rerun `computer-use-build` and restart the host.

### Reuse a local signing identity

For frequent rebuilds of `Jiuwen CUA.app`, create an **Apple Development** identity in Xcode Settings under Apple Accounts → Manage Certificates. Run `security find-identity -v -p codesigning` and save the selected 40-character fingerprint on a line of its own in `~/.computer-use/macos-signing-identity`. Subsequent builds signed with the same identity can usually retain existing grants.

Set `CUA_MACOS_SIGN_IDENTITY` to override the local setting. Builds without a configured identity, or with an explicit `-`, use ad hoc signing. Update the saved fingerprint when the certificate changes. For official release signing, see [release packaging](../../PACKAGING.md).

### Use the development host's permissions

Set the environment variable in a terminal that already has Accessibility and Screen Recording access, then build the debug driver. The process launching the SDK or MCP server must inherit the same variable.

```sh
export COMPUTER_USE_MACOS_DRIVER=parent
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

The debug executable is in `os_adapter/macos/.build/parent/computer-use-driver`. Use `unset COMPUTER_USE_MACOS_DRIVER` to return to the standalone app and test the permission flow or the system window sharing picker.

### Select capture windows before a task

On macOS 15.2 or later, the Python host can prepare specific windows before a task. Get an ordered list of `(WID, PID)` pairs from the same desktop session and have the user confirm each window in the system picker. Preparation and the task share one `Computer`.

```python
from computer_use import Computer
from computer_use.native.macos_app import prepare_window_sharing


def run_with_selected_windows(windows, run_task):
    with Computer(allow_global_input=False) as computer:
        prepare_window_sharing(computer, windows, timeout=120)
        return run_task(computer)
```

A mismatched selection, cancellation, or timeout ends preparation. Authorization ends with the driver session. The host can prepare windows again with a fresh `Computer` for the next task.
