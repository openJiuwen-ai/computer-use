# MCP: build, install and integrate from source

[Back to README](../README.md) | [简体中文](mcp.md) | [DeepAgent integration](deepagent.en.md)

Add desktop operation tools to an existing agent over stdio MCP. The agent client continues to manage its model configuration.

## 1. Prepare the environment

Follow the [source build guide](build-from-source.en.md) to set up Rust, the platform tools, and desktop permissions. Build and run the MCP server on the computer whose desktop it operates.

## 2. Install from source and build the backend

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra mcp
```

The SDK and MCP server are installed in editable mode into the checkout's `.venv`, without model dependencies. Run the following commands from the checkout root.

Build or prepare the native backend, then check desktop access:

```bash
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

## 3. Connect your agent

After installing from source, preparing the platform dependencies and building the
backend above, connect the MCP server to your own agent. The server runs on the
computer whose desktop it operates, using its own `.venv`; the agent client starts
and calls it over stdio. The agent must support MCP tool calls. To use screenshots,
the client and model must also support image input.

**1. Configure the connector.** Add `computer-use` to the agent's MCP configuration.
For clients accepting the `mcpServers` format, use this on macOS / Linux:

```json
{
  "mcpServers": {
    "computer-use": {
      "command": "/absolute/path/to/computer-use/.venv/bin/computer-use-mcp",
      "args": [],
      "env": {
        "PYTHONSAFEPATH": "1"
      }
    }
  }
}
```

Replace `command` with the absolute path to the executable in your checkout.
On Windows, use `C:/absolute/path/to/computer-use/.venv/Scripts/computer-use-mcp.exe`.
`PYTHONSAFEPATH=1` prevents same-named directories in the host's working directory
from shadowing the SDK package.

On Windows, the banner at the top of the screen shows `Jiuwen` once a script starts using the desktop.
To use your own display name, set `args` to `["--agent-display-name", "My Assistant"]` in the MCP launch configuration.
Press Esc to stop the current tool call. The call returns a user stop notice and the output collected so far, with `stopReason` set to `user_stopped` in its progress metadata.

For a connector form, such as WorkSwarm's, select **stdio**, name it `computer-use`,
set the command to the executable path above, add optional arguments as needed,
and set `PYTHONSAFEPATH=1` in the environment. The client manages configuration storage
and connector activation.

For manual server debugging, you can also run this from the checkout root:

```bash
uv run --python 3.12 --no-sync computer-use-mcp
```

For a wheel installation, install the same wheel with its `mcp` extra, for example
`uv pip install '/absolute/path/to/<wheel-filename>.whl[mcp]'`,
then run `computer-use-mcp` from that environment.

**2. Enable and verify the connection.** Save the configuration, enable the connector
and reconnect MCP; restart the agent client if needed. Confirm that it discovers
the `computer_use` and `computer_use_reset` tools, then send your agent:

```text
Use computer_use to list the running applications and verify calls to this computer's backend.
```

The tool provides `computer`, `print()` and `print_image()`. The code for this first
check is:

```python
print(computer.list_apps())
```

You should receive the backend's application list. Tool discovery verifies the MCP
connection; application enumeration verifies that the agent can call the local backend.
Then select an application with a window, use `app.read(view="both")` as described
below, and check the interface text and screenshot. Grant the required platform
permissions as described above. Use `computer_use_reset` to clear the current Python
execution session.

**3. Reload after source changes.** Follow the [source build guide](build-from-source.en.md#local-development) to update Python, Rust, or the driver, then restart the MCP connection.

On macOS, App and Element operations use object or directed input. Call a direct Computer method for global
input. Add `--no-allow-global-input` to the connector's `args` to restrict global input. The target computer
still requires system permissions.

## 4. Interface reference

SDK methods return synchronously. Select an application with `computer.app(id)`, observe it with
`app.read(view="both")`, then use methods such as `app.element(name_or_path).click()`.
Every explicit read samples again. MCP first shows the complete observation and then shows diffs by default.
Use `app.read(full=True)` for the full view. In the SDK, `observation.text` remains complete.

Every action keeps its receipt in a batched call. Automatic observations of the same scope may be coalesced.
Distinct popups and explicit reads remain separate. Object writes can include related text in
`result.observation`, with `observation_status` and `observation_error`. An observation error leaves the action
receipt available. Request screenshots explicitly and use the UI to judge the application outcome.

### Python SDK

Save this example as `list_apps.py` and run it with `uv run --python 3.12 --no-sync python list_apps.py`.

```python
from computer_use import Computer


with Computer() as computer:
    for app in computer.list_apps():
        print(app.id, app.display_name, app.is_running)
```

The context manager calls `Computer.close()` on exit. When embedding the SDK in an asyncio or GUI application,
run blocking SDK calls in a worker thread.

**Window scope.** The public interface is `Computer → App → Element`. Pass a window reference from observation
`choices` to `app.read(window=ref)` or to App methods such as `element`, `point` and `click`.
Existing Elements and image points retain their bindings. Name and path lookups can reuse the latest delivered
observation. Use `app.element(name, fresh=True)` for a live lookup.

Prefer a control's name or named path when writing reusable actions. For a control identified by an observation
number, `path = app.element(ref, window=w).get_path()` exports a path verified to match that control uniquely
in its lookup scope. In a new session, select the corresponding window and use `app.element(path, window=w)`.
Build variable option names from the task arguments.

On macOS, call `computer.list_windows(app_name=display_name)` with the exact display name to find windows across
same-name instances. Select a row from `catalogue.windows` and call `computer.app(row.app_id).read(window=row.window_ref)`.
On Windows, `computer.app(window_title=title)` binds a unique window by full title.
On macOS and Windows, `app.close_window(ref)` requests normal window closure. The caller handles save prompts.

**Screenshot coordinates.** Use pixels in the actual displayed image, with the origin at the top left.
Follow the example next to the image. The SDK converts scale and placement.

```python
p = app.point((120, 80), window=ref)  # From an App screenshot already received.
app.click(at=p)
# If the control still needs foreground mouse input, reuse the point with computer.click(target=p).

p = computer.point((120, 80))         # From a desktop screenshot already received.
computer.click(target=p)
```

A single left App coordinate click on macOS can use a selectable item's Press action when it hits an open menu item.
Use `app.click(at=p, force_pointer=True)` when the mouse event is required.

**Foreground and global input.** On macOS, `app.read()` observes a running application in place. The
`allow_foreground=True` read option is deprecated on this platform. When the app is running without a window,
use `app.reopen()` to request a window in the background. Its receipt distinguishes dispatch from confirmed window state.
On Windows, `app.read(window=ref, allow_foreground=True)` allows observation preparation and returns a `preparation` record.
Explicit `computer.click(at=(x, y))` takes platform screen coordinates. Current macOS, Windows and X11 drivers with XTEST
accept them without a screenshot. macOS uses screen points and supports negative coordinates on secondary displays.
For a point taken from a delivered screenshot, use `app.point()` or `computer.point()` to retain the image-to-screen mapping.
On macOS, `computer.click(target=p)` accepts an app image point or element and brings its window forward as needed in the same click. A desktop image point clicks the current screen location.
Global keystrokes go to the current system keyboard focus. On Linux, global input depends on the desktop's capabilities.
Use the object's `paste()` method for Linux paste. Set `Computer(allow_global_input=False)` to restrict the session's global input.

#### Dragging with visual feedback on macOS

`computer.begin_drag(start, timeout=30)` returns a synchronous `DragGesture` that holds the left button across
`move_to(target)` calls and explicit reads. This is global input; it does not bring a window forward.
Make the control visible and unobstructed first. `start` and `endpoint` below are image points created with
`app.point(..., window=ref)` from the actual delivered screenshot, including the pointer's offset within the control.

```python
gesture = computer.begin_drag(start, timeout=60)
gesture.move_to(endpoint)
app.read(window=ref, view="image")
```

After this image is delivered, compare the control's actual position with the target. If correction is needed,
derive `corrected_endpoint` from that observation and call `gesture.move_to(corrected_endpoint)` in the next MCP call.
Measure the control's response; do not assume that it follows every pointer pixel or reuse a fixed compensation.
Finish with:

```python
gesture.release()
app.read(window=ref, view="image")
```

The timeout is an absolute lifetime of 1–60 seconds from press, including reads and model latency; moves do not
extend it. An expired gesture cannot continue. A local SDK feedback loop can use
`with computer.begin_drag(start) as gesture:` to release on exit. A `dispatched` receipt does not establish alignment
or a saved result; verify the UI after release. If you enlarge a crop for inspection, map its coordinates back to
the delivered full image, including any crop offset and scaling. A custom PNG does not supply that mapping.

`app.drag(start, end, window=ref)` remains window-directed. On macOS, a control that polls the session-wide mouse
button state can see the button released despite receiving drag events, even when its window is in front.
Check its actual position or value. The caller may explicitly choose global dragging when the task permits it;
App dragging does not switch to global input automatically.

See the [SDK API](../computer_use_engine/__init__.pyi) for complete signatures. To install the SDK alone, use
`uv sync --no-dev`. See the [packaging guide](../PACKAGING.md) for development packages.

### Embed the live window preview in an MCP Apps host

An MCP Apps host advertising `io.modelcontextprotocol/ui` with MIME type
`text/html;profile=mcp-app` can render the view attached to `computer_use`. The
host must allow resource reads from the view (`serverResources`). Mount the view
when a tool call starts to show its first action. The viewer stays on the last selected app or window across calls and idle periods. With macOS screen recording access,
it shows that running app’s visible windows together in desktop order. The window picker shares only its authorized window.
The expand button requests picture-in-picture or fullscreen if the host supports it.
Resetting or ending the session clears the preview. Closing the view releases capture resources. The default resource bridge works across
machines. Set `COMPUTER_USE_PREVIEW_LOCAL_MEDIA=1` on the server only when the
view runs on the same machine to enable a dedicated loopback media connection.

For a custom web or Electron sidebar, install the local package with
`npm install /absolute/path/to/interface_adapter/mcp/preview`. Use the connected
MCP client to mount the viewer once.

```js
import { ComputerUsePreview, mcpPreview } from "@openjiuwen/computer-use-preview";

const view = ComputerUsePreview.mount(sidebarElement, mcpPreview(client));
// Call view.dispose() when the host unmounts the sidebar.
```

Direct Python SDK hosts can import `window_preview` from `computer_use_mcp.preview`.
Enter `async with window_preview(computer) as preview` before the first action.
Pass `await preview.local_url()` to `mediaPreview(url)` in a co-located frontend,
or forward the async iterator `preview.frames()` over the host's authenticated
connection. The read-only URL expires when the context closes.

## 5. Isolated desktop (Windows)

The isolated desktop runs the worker, SDK, and native driver in a Windows child session. Keyboard,
mouse focus, and screenshots stay in that session; the main desktop only shows a small preview and
never takes focus. Windows allows only one active child session, so the isolated desktop runs one
task at a time. For several independent windows, use one virtual machine per task instead of
multiple child sessions.

The first run requires the Windows password once. RDP default-credential SSO authenticates NLA but
cannot complete an interactive logon for a local account, so the already-signed-in desktop credential
cannot be reused directly. The password is stored under **current-user DPAPI** and is not requested
again; **any process running as that same Windows user can decrypt it**, so this is not a cross-user
vault. Prefer a dedicated non-admin local account for enroll, and run `computer-use-isolated clean`
when finished. Child sessions ignore a custom RDP `StartProgram` host, so `setup` installs a
**one-shot** SYSTEM scheduled task: on RemoteConnect / session logon it runs `isolated_launcher` to
inject `desktop_bridge`, then exits. No resident broker process stays in memory.

### 5.1 One-time setup

Run once from an **elevated terminal** (needed for `WTSEnableChildSessions` and the one-shot task).
Enroll the password of the account that will own the isolated desktop; avoid using a day-to-day
administrator password when possible:

```powershell
uv run --no-sync computer-use-isolated setup
# If the console script is not installed yet:
.venv\Scripts\python.exe -m computer_use_mcp.isolated setup
```

Enter the Windows password once, then verify with `computer-use-isolated status`. After a Windows
password change, rerun without elevation:

```powershell
computer-use-isolated enroll
# Or force a new prompt while the stored credential is still accepted:
computer-use-isolated enroll --force
```

`clean` removes the credential, session state, the one-shot launch task, and any leftover resident
broker from older installs.

### 5.2 Connect another agent

Add another MCP connector; the command is unchanged except for `--desktop isolated`:

```json
{
  "mcpServers": {
    "computer-use-isolated": {
      "command": "C:/absolute/path/to/computer-use/.venv/Scripts/computer-use-mcp.exe",
      "args": ["--desktop", "isolated"],
      "env": {"PYTHONSAFEPATH": "1"}
    }
  }
}
```

The client still sees `computer_use` and `computer_use_reset`. A preview appears in the lower-right
corner by default; use `--isolated-preview hidden`, `--isolated-topmost`, and
`--isolated-size 1872x1248` to change it. A second child session does not connect, so do not run
parallel isolated tasks through child sessions; use one virtual machine per parallel task.

### 5.3 Boundaries

- The child session isolates input and the desktop; it is not a security boundary. The worker keeps
  the same user's files, network, and saved credentials. Use a VM for untrusted applications.
- The stored password is only protected by current-user DPAPI: other software or model-run code under
  that user can decrypt and reuse it. Prefer a dedicated low-privilege account and run
  `computer-use-isolated clean` when done.
- The MCP client must start the server in the interactive session; a session 0 service cannot show
  the preview.
- On failure, check `computer-use-isolated status`, then
  `~/.computer-use/isolated/session-*/creator.log` and `bridge.log`.

