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

On Windows, the MCP server leaves the top of the screen clear and does not intercept Esc globally.
To stop the current call, cancel it in the client or use `computer_use_reset` to reset the session.
A reset clears Python variables and object handles. Completed actions persist.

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

The tool provides `computer`. Calling `list_apps()` directly prints the application list.

```python
computer.list_apps()
```

You should receive the backend's application list. Tool discovery verifies the MCP
connection; application enumeration verifies that the agent can call the local backend.
Then select an application with a window, use `app.read(view="both")` as described
below, and check the interface text and screenshot. Grant the required platform
permissions as described above. Use `computer_use_reset` to clear the current Python
execution session.

**3. Reload after source changes.** Follow the [source build guide](build-from-source.en.md#local-development) to update Python, Rust, or the driver, then restart the MCP connection.

Add `--no-allow-global-input` to the connector's `args` to restrict global input. The target computer
still requires system permissions.

## 4. Interface reference

SDK reads print their results and return the original Python values synchronously. In Python scripts and MCP,
assigning a result still displays app and window catalogues, accessibility trees, text pages and captured details.
Select an application with `computer.app(id)`.
`app.read(view="both")` automatically displays its tree and screenshot. Then use methods such as
`app.element(name_or_path).click()`. An explicit UI read samples again. MCP first shows the complete observation
and then shows diffs by default.
Use `app.read(full=True)` for the full view. In the SDK, `observation.text` remains complete.

Every action keeps its receipt in a batched call. Automatic observations of the same scope may be coalesced.
For a numbered control, the structured receipt can include its observed role, name and identifier in
`observed_control`. An editor without an identifier can include its observed parent's identifier.
These fields identify the control in the observation used for that action.
Distinct popups and explicit reads remain separate. Object writes can include related text in
`result.observation`, with `observation_status` and `observation_error`. An observation error leaves the action
receipt available. Request screenshots explicitly and use the UI to judge the application outcome.

On macOS, `press_key` maps `delete`, `del` and `backspace` to ⌫ in both foreground and background modes.
In Finder, `app.press_key("cmd+delete", window=ref)` moves the selected files to the Trash.
If a script previously used `delete` for forward deletion (⌦), change it to `forwarddelete`.

### Experimental foreground input

On macOS and Windows, enable system mouse and keyboard input for App, Element and visual targets when creating a session.

```python
from computer_use import Computer

with Computer(input_mode="foreground") as computer:
    app = computer.app("Example App")
    app.read()
    app.element("Search").type_text("example", replace=True)
    app.press_key("Return")
```

- Pass `--input-mode foreground` to the MCP server or DeepAgent CLI. DeepAgent also accepts `"input_mode": "foreground"` in its configuration. For a custom MCP process, pass the flag to that server.
- `app.read()` activates the app and brings its selected window forward before collecting the tree or screenshot. If several windows have no current selection, activation uses the first ordinary top-level window in the catalogue. Use `app.read(window=ref)` to choose a specific window. Check the returned `preparation` for the outcome. Listing apps or windows and reading the desktop leave the foreground unchanged.
- Input brings the original window back to the front as needed, then resolves elements and image points using current geometry. Clicks, scrolling and drags move the system pointer. The session leaves focus and the pointer in place after input.
- On macOS, a foreground click on a direct item in an `AXList` can use the visible part of the item. If the entire item is clipped, the SDK scrolls the original list and checks the item's new position and hit target before clicking. Scrolling stops on lack of progress or when the time or step limit is reached. The receipt records scrolling as preparation and reports click dispatch separately. Screen coordinates remain fixed.
- `replace=True` selects all before typing. An empty replacement clears the field. On Windows, foreground paste leaves the text on the system clipboard like `computer.paste()`. Focus, menu opening and named native actions run after foreground preparation.
- `allow_global_input=False` still blocks foreground input. An unsupported driver or failed activation returns an error. Check the target after partial dispatch before deciding whether to continue.

The directed input descriptions below apply to `input_mode="default"`.

### Background input and receipts

On macOS and Windows, App and Element prefer background execution by default. Clicks, scrolling, keys, text, paste and App drags stay on directed routes through preparation and cleanup. Supported controls can work behind another window. An application may still bring itself forward.

- Windows `app.type_text` and `app.press_key` use the selected window’s local receiver. The driver checks current focus, the internal editor and receivers retained in this session. If the destination is unclear, address a control through `app.element(...)`. Use `element.type_text(text, replace=True)` for full replacement.
- Use an app screenshot point for `app.scroll`. Element scrolling prefers the control or its containing viewport. Check the resulting offset, especially for partial pages.
- Windows App and Element paste temporarily publish text after saving restorable clipboard data. The worker and the independent input process keep in-memory copies of the original formats. They restore only the temporary version they own. A concurrent copy takes precedence. Document paste also supports a populated clipboard with restorable formats. An application may read it late. Check the inserted text when consumption is uncertain. If a standard edit control only removes the selected text, the driver reports an uncertain outcome and does not repeat the paste. Explicit `computer.paste` targets the current system focus and leaves text on the clipboard.
- On supported WPF windows the driver can ask the original window to restore its local receiver. The original window can receive App keys. Element input stays bound to its control. The application handles Tab navigation. The next input checks the new receiver. Holding Shift, Ctrl, Alt or Win in the foreground can change the meaning of queued keys such as Tab and Left. The driver skips that route for plain keys while those modifiers are held. Text input and independent editing commands remain available. A plain click can invoke a verified button. When local capture can be established and verified on an inactive queue, the driver can deliver raw presses, right clicks, drags and horizontal or vertical wheel events behind another window. It approaches from an adjacent pixel on the same receiving surface, which may trigger hover behavior. The requested point stays unchanged.
- Windows can temporarily set synchronous key state on an inactive input queue. For example, a native edit can extend a selection with Shift and a navigation key. Cursor position, system hit testing and asynchronous key state still reflect the real desktop. Some browser surfaces activate on a raw press. A plain click can use a verified default action on a button or empty editor. Raw clicks go to the requested client point. The driver balances local focus changes on an initially idle queue unless the user takes over. An App can send characters to a locally focused document window. Missing edit metadata or an unchanged length prompts a target check before continuing. Verify the effect in the application.
- Background drags display a handoff notice over the target client area, behind any covering apps. Move the pointer into the notice to end the gesture. The first press can be consumed by handoff. Wait for the notice to disappear before continuing. The receipt records `dragHandoff` and adds `localMouseEntry` only when capture and a local approach move are used. If a launcher terminates a client’s whole process tree, it can keep an [independent input owner](windows-directed-input.md#客户端可能整组退出时) alive for cleanup. An interrupted gesture reports `endReason="user_takeover"` when handoff is confirmed.
- Supported WPF text boxes can select all or move to either document boundary using text ranges. Scintilla editors can use their own navigation, selection and undo commands. Plain Left and Right can move the caret directly when the editor lacks queue focus or a foreground modifier is held. Other unmodified requests that need the Scintilla queue are skipped while a modifier is held. Undo granularity depends on the editor's history. Custom shortcuts may have different bindings.
- If an inactive window has no known keyboard receiver when a session starts, the driver can ask the window to restore local focus. For directly hosted Scintilla editors, it proceeds only when the window selects the original view, the editor confirms focus and the document still matches. Some hosts cannot restore focus. Even a failed preparation may change focus inside the application.
- A Scintilla view can switch documents. The driver checks the document identity reported by the editor. You can edit a stable tab even when several are open. A changed identity stops further input without replaying the prefix. There is still a gap between a cross-process check and dispatch.
- For native Windows menus, use `item.open_menu()` or an ordinary `item.click()`. The SDK can navigate the original window’s menu loop by owner, menu handle and item position, including menus opened by a shortcut. It skips only the system proxy that could generate desktop keys. Forced pointer clicks, right clicks and double clicks retain their gesture. If global input is needed, check the receipt and the current menu state before explicitly calling `computer.click(target=item)`.
- On Windows, `app.press_key("ctrl+n")` and `element.press_key("ctrl+n")` work without a published accelerator. If no matching command is available, the driver can send the primary key synchronously with its modifiers on a separate background queue. With no known focused child, an App can also send plain keys and shortcuts to the original window. An Element stays bound to its control. After a `dispatched` receipt, read the window to check the effect. To ask the desktop to handle a shortcut such as Alt+Tab, explicitly call `computer.press_key`.
- If no route can complete the operation, inspect the error, preparation effects and actual state before choosing a `computer` method. Explicit `computer.click(target=p)` accepts the same element or app image point. Check partial or uncertain effects before repeating any input.

On Windows, inspect `result.impact["attempts"][i]["actual"]` for each attempt.
`foreground_changed` includes switches even when the original window was restored.
When present, `desktop_changes` reports observed changes to `keyboard_focus`, `cursor`, `target_order` and
`clipboard`. Windows compares the nearest visible window above the target. It skips hidden windows,
windows entirely outside all displays and recognized SDK pointer and drag handoff windows. A partial intersection
with any display counts even without overlap with the target. A broken observation chain yields unknown order. A neighbor can
also change this order. Brief changes between samples can go undetected.
`input_activity` includes user activity. `global_input` tracks global input sent by the driver.
The values are `yes`, `no` and `unknown`. Missing or unknown evidence cannot establish that nothing changed.
The optional `capture` field reports observed changes in mouse capture.

For Windows directed keys and text, each entry in `impact["attempts"]` on a result or `ComputerUseError` may include the following evidence.

- A `mechanism_family` of `virtualRuntime` identifies local receiver restoration. Preparation can change local focus. The `dispatch` field describes the requested key or text separately. A `documentCommand` uses an editor or text range command.
- In `input_progress`, `unit` distinguishes UTF-16 code units, key events and an entire command. Compare `planned` with the lower bounds for transport acceptance (`accepted_at_least`) and confirmed effects (`confirmed_at_least`). Applications can filter accepted characters. Missing progress cannot establish zero delivery.
- Check `stop_reason` and any outstanding keys in `held`. If dispatch is partial or unknown, or `more_may_have_run` is true, read the original target first. Avoid resuming at a code unit offset, replaying the request or sending global input automatically.
- Character delivery normally yields to takeover or cancellation at a Unicode grapheme boundary. A receiver change, timeout or disconnect can interrupt it sooner. Cancellation progress and operation cleanup are reported separately.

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
    computer.list_apps()
```

Use `apps = computer.list_apps()` to keep the displayed list for further work. A read that captures a screenshot
prints its byte count in the terminal and returns the PNG in `observation.screenshot`. MCP displays the image.
The context manager calls `Computer.close()` on exit. When embedding the SDK in an asyncio or GUI application,
run blocking SDK calls in a worker thread.

**Window scope.** The public interface is `Computer → App → Element`. Pass a window reference from observation
`choices` to `app.read(window=ref)` or to App methods such as `element`, `point` and `click`.
Existing Elements and image points retain their bindings. Name and path lookups can reuse the latest delivered
observation. Use `app.element(name, fresh=True)` for a live lookup.

On macOS and Windows drivers with catalogue support, call `computer.list_windows(app_name=display_name)` with the exact display name to find windows across
same-name instances. On macOS, if a display name has no match, an exact bundle name can identify a single running app, such as
`TextEdit` when its display name is localized. Select a row from `catalogue.windows` and call
`computer.app(row.app_id).read(window=row.window_ref)`.
On Windows, `computer.app(window_title=title)` binds a unique window by full title.
Windows `app.reopen()` can restore a hidden or minimized window of the bound instance.
Windows accepts spellings such as `Enter`, `Esc` and `Ctrl+Shift+N`. Each line break in `type_text`
sends one Return character. Use `paste` for literal multiline text or tabs. Check the original
target after dispatch before choosing another action.
For a new application, the first explicit read requests a nonactivating launch with `SW_SHOWNOACTIVATE` and checks
for a matching window. The startup summary reports observed foreground changes. An application can ignore the request.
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

To aim a screenshot click, preview the point in one tool call.

```python
p = app.point((120, 80), window=ref)
p.preview()
```

Window and desktop screenshots have right and bottom rulers starting at zero. Their ticks span the whole PNG,
including the margins. Screenshot content starts at `(0, 0)`. Use points inside the content for input.

MCP returns a 3x magnified crop with a crosshair at the selected point. Both images place the horizontal ruler
below the content and the vertical ruler to its right. The full screenshot has ticks every 20 pixels and labels
every 100. The crop has ticks every 5 original screenshot pixels and labels every 20, in that same coordinate system.
To correct the aim, use `p = p.at((x, y))` and call `p.preview()` again. The corrected point stays on the original
screenshot even after a new read of the same window.
To inspect the preview before deciding, end the call and use `app.click(at=p)` in the next one.
A click issued in the same script runs before you see the preview. Desktop screenshot points use the same `p.preview()`, followed by `computer.click(target=p)`.
In a plain Python session, `png = p.preview()` synchronously returns PNG data for the caller to display.

![Queue screenshot with full-canvas rulers](assets/screenshot-point-rulers.png)

![3x preview of point (1437, 633) on the same screenshot](assets/screenshot-point-zoom.png)

If a later read delivers a new window image, existing points keep their original mapping. Calling `app.point()` again
selects from the newly delivered image.

A single left App coordinate click on macOS can use a selectable item's Press action when it hits an open menu item.
Use `app.click(at=p, force_pointer=True)` when the mouse event is required.

**Foreground and global input.** By default, macOS `app.read()` observes a running application in place. The
`allow_foreground=True` read option is deprecated on this platform. When the app is running without a window,
use `app.reopen()` to request a window in the background. Its receipt distinguishes dispatch from confirmed window state.
On Windows, `app.read(window=ref, allow_foreground=True)` allows observation preparation and returns a `preparation` record.
Explicit `computer.click(at=(x, y))` takes platform screen coordinates. Current macOS, Windows and X11 drivers with XTEST
accept them without a screenshot. macOS uses screen points and supports negative coordinates on secondary displays.
For a point taken from a delivered screenshot, use `app.point()` or `computer.point()` to retain the image-to-screen mapping.
On macOS and Windows, `computer.click(target=p)` accepts an app image point or element and brings its window forward as needed in the same click. A desktop image point clicks the current screen location.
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

`gesture.status()` reads the native state through the connection that created the gesture. It automatically prints
the sample. The call sends no input and preserves the original deadline and connection. `holding` means the native
down/up pair was still open at sampling time. `expired` means it ended at its deadline, and `released` indicates
another terminal state. `unknown` means the driver
cannot confirm the gesture state. `remainingMs` and `timeoutMs` are milliseconds; `sampledAtUptimeMs` uses the driver's
monotonic clock. `position` is the last dispatched native screen point, not an image-pixel coordinate.
The deadline continues while images are delivered and the model responds; a sample does not guarantee the gesture
is still held when the result arrives. App `holding` does not promise a system-wide pressed-button state.
When the original recipient disappears, a terminal gesture can carry `releaseDispatch=notDispatched`; it does not
confirm that the control received mouse-up. See [window-directed drag semantics](app-drag.md).

`move_and_observe()` returns `DragFeedback(action, observation, gesture, ...)`: move, read, then sample native state.
The SDK prints the move receipt, observation summary and sampled state and returns their fields. MCP also displays the captured image.
If reading or querying state fails after movement, the original exception is raised with the completed parts in
`drag_feedback`, and the feedback identifies the missing stage. The move is never automatically replayed.
An observation without an image returns `observation_error`; check what already happened before issuing input again.
Older drivers without the state capability fail explicitly instead of synthesizing state from a local timer.
Ordinary `begin_drag()`, `status()` and `release()` calls do not add screenshots; release receipts are delivered as usual.

A Windows App drag follows mouse capture within the original window. When the user switches to the target or moves the real pointer into its exposed area, the driver stops the gesture. A result with `endReason="user_takeover"` and `releaseDispatch="notDispatched"` indicates cancellation without sending an up event that could trigger a click. Stop the task until the user returns control.

`app.drag(start, end, window=ref)` is a window-directed, one-shot drag. On macOS and Windows, either endpoint can be an element or a point from the same window. Controls that poll the system's
pressed-button state may receive directed drag events while still reading the left button as up, even in a foreground window.
`App.begin_drag()` has the same compatibility boundary. Verify the control's actual position or value, and choose global input
explicitly when the task permits it; App dragging never switches routes automatically.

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

The client still sees `computer_use` and `computer_use_reset`. A resizable preview window appears
by default, and it can be maximized. The window size only affects the monitor view; it does not
change the isolated desktop resolution. The window opens at native 1:1 when the desktop fits the
screen, and scales the whole desktop into the work area when it does not. Dragging the window
larger than the desktop returns to 1:1; dragging it smaller scales the whole desktop into the
current window. Minimize sends the preview to the taskbar and does not stop the isolated desktop
task. Clicking the picture does not steal focus from the main desktop.
Omit `--isolated-size` and the desktop becomes the largest 1:1 view that fits the primary
screen's working area, so another machine does not need a new size. Pass
`--isolated-size 1872x1248` when the resolution must stay fixed.
Use `--isolated-preview hidden` or `--isolated-topmost` to change the window.
A second child session does not connect, so do not run parallel isolated tasks through child
sessions; use one virtual machine per parallel task.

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
