# Touch input on phones

[中文](mobile-touch.md) · [Python API](../computer_use_engine/__init__.pyi)

Each phone is a separate `Computer`. Connect with the [iOS](../os_adapter/ios/GUIDE.md), [Android](../os_adapter/android/GUIDE.md) or [HarmonyOS](../os_adapter/harmonyos/GUIDE.md) adapter and select an application with `app = phone.app(app_id)`. Each adapter works exclusively in the foreground of its own phone.

## Choosing an operation

| Goal | Example |
| --- | --- |
| Tap or scroll a control | `item.click()`, `item.scroll("down", pages=0.3)` |
| Ordinary press and drag | `app.drag(start, end)` |
| Long press | `app.gesture(item).hold(0.8).perform()` |
| Stop with little momentum | `app.gesture(start).move_to(end, duration=0.3).hold(0.12).perform()` |
| Fling | `app.gesture(start).move_to(end, duration=0.15).perform()` |
| Pause between contacts | `app.gesture(item).up().hold(0.25).down(item).perform()` |

`scroll("down")` moves down through content, usually by moving the finger up. `move_to` specifies the actual finger position. The device and app control momentum, rebound and snapping. A fixed distance can produce different results across controls. A very small movement may register as a tap.

For a nested list, select the intended scrollable control. Ordinary scrolling uses the local visible area when available. For competing gestures, choose the initial direction with a short first segment. Automatic strokes favor interior points. Explicit coordinates preserve the requested start, including the edge of the screen. System navigation gestures vary by phone and settings.

## Coordinates and paths

`app.gesture()` accepts elements in that app and pixels of one delivered app image. Inspect the image and adjust these example coordinates before use.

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

`phone.gesture()` sends direct device input. Bare coordinates use logical screen points on iOS and physical pixels on Android and HarmonyOS. For a device screenshot, use `phone.point((x, y))` to retain the image mapping. With `allow_global_input=False`, use `app.gesture()` inside the app. Read a new image after a rotation, fold, keyboard transition or application switch.

## Multiple fingers

Each finger has its own timeline starting at zero. Durations are in seconds. The default finger is 0 and `gesture(start)` is shorthand for `gesture().down(start)`. These two fingers press together and move apart.

```python
view = app.read(view="image")
g = app.gesture()
g.finger(0).down((320, 520)).move_to((180, 520), duration=0.4)
g.finger(1).down((480, 520)).move_to((620, 520), duration=0.4)
result = g.perform()
```

Recording has no input effects. While the finger is down, `hold()` keeps it in place. While up, it delays the next press. `perform()` submits the entire plan once and releases remaining fingers at the end of the longest active timeline. Create a new plan for each operation. The device schedules moves locally over both USB and Wi-Fi. Prefer the existing click interface for simple taps and double taps. Desktop `begin_drag()` retains its real-time behavior.

## Checking results

- `dispatched` confirms dispatch. Inspect the observation attached to an app action. After direct input, `phone.read()` shows the actual foreground, including navigation away from the original app.
- The SDK samples content around the touch for a bounded period. Read again if motion is still in progress, the observation is missing, or only the image shows the result. Avoid repeating input based on an old value.
- On iOS, WDA may capture frames in device memory during the first observation after a fling. It compares the area around the touch without saving these frames or sending them to the host. Accessibility sampling continues if frame capture is unavailable.
- Select recycled list items by current content after scrolling. Available record identifiers help detect reuse. Some interfaces expose no such identifiers.
- Prefer `field.type_text(...)` to edit the same field across a keyboard change. Inspect the current keyboard for candidates or a Send key. Verify the final value after composition and autocorrection.
- Let the user unlock a locked phone. Check the foreground after a permission prompt, manual takeover or navigation. For an error with `effect` of `partial` or `possible`, verify what happened before sending more input. Reconnect and observe if the session was retired.

## Platform limits

| Adapter | Scheduling and limitations |
| --- | --- |
| Android | Instrumentation schedules `MotionEvent` locally, with independent presses and lifts. The driver attempts to cancel active contacts on ADB loss. Rebuild or update any previously installed test driver. |
| iOS | Use the matching WebDriverAgent. On iOS 26.5, adding a new contact midway through another one can inject an extra tap. The SDK rejects that pattern before dispatch. Start fingers together, hold one in place as needed and release them independently. XCTest may lengthen short gaps between separate contacts. A submitted action can outlive host cancellation. |
| HarmonyOS | Straight paths can use `uinput`. Complex plans use a temporary ARM64 UITest extension. The 7.x pointer matrix requires simultaneous presses and lifts within each overlapping group. Movement can differ between fingers, and groups can be sequential. A matrix already submitted to the system may run to completion. |

For portability, press and lift the fingers together. Use explicit touch for long presses. Mouse hover and secondary clicks have different semantics.

The last finger must lift before the driver command limit of 30 seconds on iOS, 25 seconds on Android or 20 seconds on HarmonyOS. The plan must also fit any shorter time remaining on the caller's deadline. Total latency includes preparation, device scheduling and observation. See [design and validation](design/mobile-touch.md) for the scope of device testing.
