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
For a numbered control, the structured receipt can include its observed role, name and identifier in
`observed_control`. An editor without an identifier can include its observed parent's identifier.
These fields identify the control in the observation used for that action.
Distinct popups and explicit reads remain separate. Object writes can include related text in
`result.observation`, with `observation_status` and `observation_error`. An observation error leaves the action
receipt available. Request screenshots explicitly and use the UI to judge the application outcome.

### Multiple actions and delayed results

Run known steps in order in one synchronous tool script. You can bind controls in advance
or use a previously delivered number such as `app.element(21, window=win).click()`.
Inputs run immediately. The SDK automatically shares the final observation across compatible
edits, keys and clicks. It refreshes window and receiver information as needed.

This example assumes that editing the destination cannot change the express option and that
the user wants express delivery and one submission. `first` is the observation that supplied the numbers.

```python
dest, express, save = (app.element(i, window=win) for i in (12, 17, 21))
toggle = express.state_in(first).toggle
if toggle in ("on", "off"):
    dest.type_text("Lake", replace=True)
    if toggle == "off":
        express.click()
    result = save.click()
    print(result.status)
else:
    print("Check the express option before editing")
```

`state_in` uses the original captured object. It makes no live query. An unreported or
contradictory field is `None`. A mixed checkbox has `toggle="mixed"`. Selecting a different
window or using a stale control cannot substitute another object's state. If an earlier step
may affect the decision, use a fresh `express.read()` at that point.

Use `result.status` for the receipt. For a decision that depends on a change, inspect
`result.observation` before the next write, or request a fresh `app.read(window=win, view="both")`.
The explicit read also supplies a compatible pending observation. A read after inspecting
a result still refreshes the UI. Check a transient menu or dialog while it is open.

Accessing `observation`, `observation_status`, `observation_error`, `window_lifecycle` or `choices`
resolves a pending observation once. Earlier steps superseded before inspection retain their
receipts with `observation=None` and `observation_status="not_requested"`.
An error before the next input preserves the preceding action. A cancellation starts no new read.

The SDK completes pending observations before the script ends or its Computer closes.
Key release and foreground restoration stay within the original action. Independent scripts
have separate observation scopes. Standalone Python SDK calls complete their observations
synchronously before returning.

For a delayed status, compare the previous value with a unique new fact. A stable status
element can wait for a case-sensitive literal with
`status.read(until_text=expected, timeout_ms=1800)`. A wait shares one budget across
samples (default 2000 ms, valid range 1 to 30000 ms). Omit the cursor. Only the last
observation is published. It can still show the old value. Check the returned text,
including the source and meaning of the match. For example, `Saved #1` also matches
an old `Saved #19`. If the status always ends with a period, include it in `Saved #1.`
and verify that the match belongs to the current order's status. A failed read or
cancellation can still raise. Keep the original receipt and avoid repeating an uncertain submission.
Long text may appear as excerpts. To check a missing match, inspect the captured facts with
`observation.read_details(element=ref)`. To read current text, start with `element.read_text()`
and continue with `element.read_text(cursor=page.next)` when the page has a next cursor.
While waiting, the SDK tries to keep an excerpt containing the literal in the requested subtree.
Separate related branches may appear in the observation without ending the wait. Verify the control
number, field and complete message. Generated roles, labels and excerpt markers also appear in
displayed text and cannot prove task completion on their own. Uncollected text remains unknown.
If the app replaces the message on every save, bind the stable status region that
contains it and read that subtree. If the region itself disappears, recheck the
original window. A previous reference still identifies the original object.
See [execution progress](design/execution-progress.md) for recovery after an interruption.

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

On macOS, call `computer.list_windows(app_name=display_name)` with the exact display name to find windows across
same-name instances. If a display name has no match, an exact bundle name can identify a single running app, such as
`TextEdit` when its display name is localized. Select a row from `catalogue.windows` and call
`computer.app(row.app_id).read(window=row.window_ref)`.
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

To inspect a screenshot point before clicking, end the tool call after the preview.

```python
p = app.point((120, 80), window=ref)
p.preview()
```

MCP returns a 3x magnified crop around the selected point. The crosshair marks the point, and the rulers
give coordinates on the screenshot used to create it.
To correct the aim, pass those coordinates to `app.point()` for the same window and preview the new point.
If you want to inspect the result first, call `app.click(at=p)` in the next tool call. A preview also permits
a click in the same call. Check the receipt before sending another click. For desktop screenshot points, use
`p.preview()` and `computer.click(target=p)`.
In a plain Python session, `png = p.preview()` synchronously returns PNG data for the caller to display.
If a later read delivers a new window image, existing points keep their original mapping and new points use the new image.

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

#### Dragging with visual feedback

`app.begin_drag(start, window=ref, timeout=30)` and `computer.begin_drag(start, timeout=30)`
synchronously return the same `DragGesture` type. The App method directs input to the original application
and window bound at mouse-down; the Computer method uses the system-wide mouse. Both routes are implemented
by capable macOS, Windows and Linux X11 drivers; Wayland is not supported. Calls depend on driver capabilities.
Unsupported drivers reject them; App input never silently becomes global input.

Use SDK code through the normal `computer_use` tool. First read the window and let the model receive the image.
In the following call, use the retained `app` and `ref`, replacing the example coordinates with points from that image:

```python
gesture = app.begin_drag((120, 240), window=ref, timeout=60)
feedback = gesture.move_and_observe((260, 240))
```

MCP automatically presents the action receipt, fresh image, coordinate provenance and native gesture state,
including the remaining lifetime, even when the result is only assigned to a variable and not printed.
An App gesture observes its original window by default. Subsequent tuple coordinates refer to that window's
latest delivered image; an `app.point(..., window=ref)` retains the image mapping from when it was created.
Do not mix in screen coordinates or coordinates from another window's image.

After the tool call ends and the model receives the new image, compare the control's actual position with its target.
If a correction is needed, make it in the next call:

```python
feedback = gesture.move_and_observe((252, 240))
```

Choose the correction from the new image. Do not assume one-to-one motion between the control and pointer,
or reuse a fixed offset. The existing `move_to()` followed by an explicit `app.read()` remains available.
MCP does not pause or reorder code: a script that reads an image and immediately releases will still do both,
without a new model decision between them. When ready to release, use another call:

```python
gesture.release()
app.read(window=ref, view="image")
```

When the task permits global input, choose it explicitly. Global gestures do not foreground the window;
the control must be visible and unobstructed:

```python
gesture = computer.begin_drag(app.point((120, 240), window=ref), timeout=60)
feedback = gesture.move_and_observe(app.point((260, 240), window=ref), app=app, window=ref)
```

`timeout` is an absolute lifetime of 1–60 seconds from mouse-down, including reads and model response time.
Moves do not renew it, and an expired gesture cannot continue. Local SDK loops can use
`with app.begin_drag(start, window=ref) as gesture:` to release on exit; global gestures also support context management.
`dispatched` does not mean the control is aligned or a result is saved: verify the UI after release.
If you crop or scale an image for analysis, map its coordinates back to the delivered full image using the crop offset
and scale. A custom PNG does not automatically provide that mapping.

`print(gesture.status())` reads the native state through the connection that created the gesture, without sending input,
renewing the deadline or reconnecting. `holding` means the native down/up pair was still open at sampling time;
`expired` means it ended at its deadline, and `released` indicates another terminal state. `unknown` means the driver
cannot confirm the gesture state. `remainingMs` and `timeoutMs` are milliseconds; `sampledAtUptimeMs` uses the driver's
monotonic clock. `position` is the last dispatched native screen point, not an image-pixel coordinate.
The deadline continues while images are delivered and the model responds; a sample does not guarantee the gesture
is still held when the result arrives. App `holding` does not promise a system-wide pressed-button state.
When the original recipient disappears, a terminal gesture can carry `releaseDispatch=notDispatched`; it does not
confirm that the control received mouse-up. See [window-directed drag semantics](app-drag.md).

`move_and_observe()` returns `DragFeedback(action, observation, gesture, ...)`: move, read, then sample native state.
Direct SDK callers consume those fields themselves; MCP automatically presents the available parts in its normal tool result.
If reading or querying state fails after movement, the original exception is raised with the completed parts in
`drag_feedback`, and the feedback identifies the missing stage. The move is never automatically replayed.
An observation without an image returns `observation_error`; check what already happened before issuing input again.
Older drivers without the state capability fail explicitly instead of synthesizing state from a local timer.
Ordinary `begin_drag()`, `status()` and `release()` calls do not add screenshots; release receipts are delivered as usual.

When both points are known in the same window image, prefer one call to `app.drag(start, end, window=ref)`.
Use a segmented drag when you need to observe the interface before choosing the next point. On macOS, an
application may finish a drop during movement, even when the SDK still reports `holding`. Finish the paired
release and check what reached the destination before attempting another drag.

For either kind of window-directed drag, controls that poll the system's button state may receive directed events
while reading the left button as up, even in a foreground window. Verify the control's actual position or value.
App dragging never switches to global input automatically.

See the [SDK API](../computer_use_engine/__init__.pyi) for full signatures. To install only the SDK, use `uv sync --no-dev`.
For development packages, see [packaging](../PACKAGING.md).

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

