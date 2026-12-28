// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace ComputerUse.Windows
{
    internal sealed class NativePointerLayout
    {
        internal readonly NativeCaptureGeometry Canvas;
        internal readonly NativeCaptureGeometry[] Displays;
        internal readonly string Signature;
        internal NativePointerLayout()
        {
            var canvas = SystemInformation.VirtualScreen;
            Canvas = Geometry(canvas);
            var screens = Screen.AllScreens.OrderBy(s => s.DeviceName, StringComparer.Ordinal).ToArray();
            if (screens.Length < 1 || screens.Length > 32 ||
                screens.Select(s => s.DeviceName).Distinct().Count() != screens.Length)
                throw new Failure("observation_unavailable", "display layout is unavailable");
            Displays = screens.Select(s => Geometry(s.Bounds)).ToArray();
            Signature = canvas.ToString() + "|" + String.Join("|", screens.Select(s => s.DeviceName + ":" + s.Bounds));
        }

        static NativeCaptureGeometry Geometry(Rectangle r)
        {
            return new NativeCaptureGeometry(r.X, r.Y, r.Width, r.Height, 1);
        }
    }

    // Uses HWND identity and physical screen geometry. No UIA traversal,
    // legacy input strategy, clipboard or synthetic keyboard focus is involved.
    internal sealed partial class NativeWindowsPointer : INativePointerProvider, INativeForegroundWindow,
                                                         INativeCapturedPointerProvider,
                                                         INativeGlobalPointer,
                                                         INativeElementPointerProvider,
                                                         INativeElementVisibilityProvider,
                                                         INativePointerClickTimingProvider
    {
        [DllImport("user32.dll")]
        static extern uint GetDoubleClickTime();
        [DllImport("user32.dll", EntryPoint = "SystemParametersInfoW", ExactSpelling = true)]
        static extern bool WheelSystemParameter(uint action, uint parameter, out uint value, uint flags);

        static uint? CurrentWheelRouting()
        {
            uint routing;
            return WheelSystemParameter(0x201c, 0, out routing, 0) ? (uint?)routing : null;
        }
        public NativePointerClickTiming ClickTiming()
        {
            var box = SystemInformation.DoubleClickSize;
            return new NativePointerClickTiming { Milliseconds = (int)GetDoubleClickTime(), Width = box.Width,
                                                  Height = box.Height };
        }
        readonly NativeReadStore windows;
        readonly bool globalInputAllowed;
        readonly NativePointerCaptures captures;
        sealed class Target
        {
            internal Dictionary<string, object> Binding;
            internal string[] Within;
            internal NativeWindowRecord Interaction;
            internal NativePointerPoint Point;
            internal string Kind;
        }

        readonly Func<Dictionary<string, object>, Request, object> pair;
        readonly NativeUiaObjects objects;
        internal NativeWindowsPointer(NativeReadStore windows, NativePointerCaptures captures, bool allowGlobalInput = false,
                                      Func<Dictionary<string, object>, Request, object> pair = null, NativeUiaObjects objects = null)
        {
            this.objects = objects;
            this.pair = pair;
            this.windows = windows;
            globalInputAllowed = allowGlobalInput;
            this.captures = captures;
        }

        public NativePointerCapture Capture(Dictionary<string, object> target, Request r)
        {
            r.Check();
            return captures.Get(target);
        }

        public NativeCaptureGeometry ScreenFor(NativePointerPoint[] points, Request r)
        {
            r.Check();
            var layout = new NativePointerLayout();
            foreach (var point in new[] { points[0], points[points.Length - 1] })
                if (!layout.Displays.Any(display => NativePointerCapture.Contains(display, point)))
                    throw new Failure("invalid_request", "global pointer location is outside the active displays");
            NativeInputAccess.RequireForeground();
            var queue = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            var receiver = Native.GetGUIThreadInfo(0, ref queue) && queue.Capture != IntPtr.Zero ? queue.Capture :
                Native.WindowFromPoint(new Native.POINT { X = points[0].X, Y = points[0].Y });
            NativeInputAccess.RequireWindow(receiver);
            return layout.Canvas;
        }
        public NativePointerState Read(Dictionary<string, object> target, NativePointerPoint point,
                                       NativePointerGestureIntent gesture, bool dragging, Request r)
        {
            return ReadCaptured(target, point, gesture, dragging, null, r);
        }
        public NativePointerState ReadCaptured(Dictionary<string, object> target, NativePointerPoint point,
                                               NativePointerGestureIntent gesture, bool dragging,
                                               NativeCapturedWindowFrame frozenWindow, Request r)
        {
            string kind = gesture.Kind;

            r.Check();
            if (!Native.Interactive())
                throw Failure.DesktopUnavailable("pointer input requires the unlocked interactive desktop");
            if (dragging)
                foreach (int key in new[] { 2, 4, 16, 17, 18, 91, 92 }

                )
                {
                    if ((Native.GetAsyncKeyState(key) & 0x8000) != 0)
                        throw new Failure("input_unavailable", "unowned input became held during the drag");
                }

            var image = captures.Get(target);
            if (frozenWindow == null && target["surface"] != null)
                image.RequireCapturedPoint(point);
            else
                image.RequirePoint(point);
            if (new NativePointerLayout().Signature != image.Layout)
                throw new Failure("snapshot_expired", "display layout changed; read and view a new image");
            var window = windows.Validate(target, r);
            // Desktop coordinates address the visible desktop, including the
            // taskbar and popups. There is no fixed-window hit-test or activation.
            if (window == null)
            {
                NativeInputAccess.RequireForeground();
                var desktopRecipient = Native.WindowFromPoint(new Native.POINT { X = point.X, Y = point.Y });
                var desktopInput = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
                if (Native.GetGUIThreadInfo(0, ref desktopInput) && desktopInput.Capture != IntPtr.Zero)
                    desktopRecipient = desktopInput.Capture;
                NativeInputAccess.RequireWindow(desktopRecipient);
                return new NativePointerState { Ready = true, PhysicalReady = true, Foreground = true,
                                                ForegroundReady = true, Recipient = desktopRecipient,
                                                ProjectedPoint = point };
            }

            IntPtr handle = window.Native.Handle;
            if (!Native.IsWindowVisible(handle) || !Native.IsWindowEnabled(handle))
                throw new Failure("input_unavailable", "the selected window is hidden or disabled");
            windows.RequireNoKnownModal(window, r);
            if (Native.IsIconic(handle))
            {
                if (kind != "click" || frozenWindow != null)
                    throw new Failure("input_unavailable", "the original captured window is minimized");
                // The minimized frame cannot project the captured pixels. A selected
                // foreground preparation can restore this same HWND and recheck the mapping.
                var queue = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
                bool blocked = Native.GetGUIThreadInfo(0, ref queue) && queue.Capture != IntPtr.Zero &&
                               !Native.Inside(handle, queue.Capture);
                return new NativePointerState {
                    MinimizedCapture = true, CaptureBlocked = blocked, Foreground = Native.GetForegroundWindow() == handle,
                    Native = new Target { Binding = new Dictionary<string, object>(target), Kind = kind }
                };
            }
            uint pid;
            var gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            uint targetThread = Native.GetWindowThreadProcessId(handle, out pid);
            bool threadKnown = Native.GetGUIThreadInfo(targetThread, ref gui);
            bool ownedGrab = threadKnown && Native.Inside(handle, gui.Capture);
            Rectangle bounds = Native.Bounds(handle);
            var currentWindow = new NativeCapturedWindowFrame(bounds.X, bounds.Y, bounds.Width, bounds.Height,
                                                               Native.WindowDpi(handle));
            // A window move/resize may be the drag's intended effect. Continue
            // its original absolute path only under that window's actual grab.
            NativeCapturedPointerFrame.RequireWindow(image, frozenWindow, currentWindow, dragging && ownedGrab);
            if (frozenWindow == null)
                point = NativeCapturedPointerFrame.Project(image, currentWindow, point);
            var foreground = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            bool foregroundKnown = Native.GetGUIThreadInfo(0, ref foreground);
            IntPtr hitWindow = Native.WindowFromPoint(new Native.POINT { X = point.X, Y = point.Y });
            bool hit = Native.Inside(handle, hitWindow);
            bool captureBlocked =
                foregroundKnown && foreground.Capture != IntPtr.Zero && !Native.Inside(handle, foreground.Capture);
            // A confirmed attached menu may consume one click outside itself
            // to dismiss, just as with hand input. Do not activate or replay it.
            bool menuCapture = captureBlocked && kind == "click" && gesture.Count == 1;
            if (menuCapture)
                menuCapture = windows.IsAttachedMenuCapture(window, foreground.Capture, r);
            bool noOtherGrab = foregroundKnown && (!captureBlocked || menuCapture);
            bool route = noOtherGrab &&
                         (dragging && ownedGrab || hit && (!dragging || threadKnown && gui.Capture == IntPtr.Zero));
            IntPtr foregroundWindow = Native.GetForegroundWindow();
            bool active = foregroundWindow == handle;
            bool foregroundReady = menuCapture ||
                (kind == "scroll" ? active : Native.PointerForeground(handle, foregroundWindow));
            bool physicalReady = route;
            // A hidden foreground can leave even an idle, reachable window
            // without the submitted click. Prepare the original HWND first.
            bool competingForegroundHidden = !foregroundReady && gesture.CanActivateWindow &&
                foregroundWindow != IntPtr.Zero && !Native.IsWindowVisible(foregroundWindow) &&
                Native.IsWindow(foregroundWindow) && Native.GetForegroundWindow() == foregroundWindow;
            bool natural =
                !foregroundReady &&
                NativePointerClickAdmission.NaturalActivation(
                    gesture, physicalReady, hit,
                    NativePointerClickAdmission.QueueIdle(foregroundKnown, foreground.Capture, foreground.Flags) &&
                        NativePointerClickAdmission.QueueIdle(targetThread != 0 && threadKnown, gui.Capture, gui.Flags),
                    competingForegroundHidden);
            // A single requested physical click may itself activate its live,
            // reachable original window. Windows may consume that click; the
            // existing receipt records submission only and never replays it.
            route = physicalReady && (foregroundReady || natural);
            // WM_MOUSEWHEEL may route to focus rather than hover depending on
            // user settings. Do not send window-scoped wheel input elsewhere.
            if (kind == "scroll")
                route = route && active && threadKnown && Native.Inside(handle, gui.Focus);
            if (route)
            {
                NativeInputAccess.RequireForeground();
                NativeInputAccess.RequireWindow(handle);
                if (menuCapture)
                    NativeInputAccess.RequireWindow(foreground.Capture);
                if (natural)
                    NativeInputAccess.RequireWindow(hitWindow);
            }

            windows.Validate(target, r);
            r.Check();
            return new NativePointerState {
                Native = new Target { Binding = new Dictionary<string, object>(target), Point = point, Kind = kind },
                CurrentWindowBounds = currentWindow,
                ProjectedPoint = point,
                Ready = route,
                PhysicalReady = physicalReady,
                NaturalActivation = natural && route,
                Foreground = active,
                ForegroundReady = foregroundReady,
                CaptureBlocked = captureBlocked && !menuCapture,
                Recipient = foregroundKnown && foreground.Capture != IntPtr.Zero ? foreground.Capture : hitWindow
            };
        }

        public void RequireIdle(Request r)
        {
            NativeGlobalInput.Require(globalInputAllowed);
            r.Check();
            NativeDesktopState.RequireInput();
            Native.Released();
            r.Check();
        }

        public void Activate(NativePointerState state, Request r)
        {
            var selected = (Target)state.Native;
            RequireIdle(r);
            var window = selected.Interaction == null
                             ? windows.Validate(selected.Binding, r)
                             : new NativeUiaBoundary(windows).Validate(selected.Binding, selected.Within, r);
            if (selected.Interaction != null)
                NativeUiaBoundary.SameWindow(selected.Interaction, window, r);
            window.Native.Validate();
            r.Check();
            // A denied SetForegroundWindow is reported by subsequent readiness
            // observation. Never attach threads, fake Alt, or restore foreground.
            Native.Foreground(window.Native, true, r, true,
                              () =>
                              {
                                  var current = selected.Interaction == null
                                                    ? windows.Validate(selected.Binding, r)
                                                    : new NativeUiaBoundary(windows).Validate(selected.Binding,
                                                                                              selected.Within, r);
                                  NativeUiaBoundary.SameWindow(window, current, r);
                              });
            if (selected.Interaction != null)
                NativeUiaBoundary.SameWindow(
                    window, new NativeUiaBoundary(windows).Validate(selected.Binding, selected.Within, r), r);
        }

        void INativeForegroundWindow.Show(Dictionary<string, object> target, Request r)
        {
            Native.Foreground(windows.Validate(target, r).Native, true, r);
        }

        void INativeForegroundWindow.Prepare(Dictionary<string, object> target, bool focus, bool text,
                                             Request r, List<string> preparation)
        {
            var original = windows.Validate(target, r);
            var window = original.Native;
            if (!Native.PointerForeground(window.Handle, Native.GetForegroundWindow()) || Native.IsIconic(window.Handle))
            {
                r.Check();
                bool previous = r.Effect;
                try
                {
                    Native.Foreground(window, true, r, true,
                        () => NativeUiaBoundary.SameWindow(original, windows.Validate(target, r), r));
                }
                finally
                {
                    if (r.Effect && !previous) preparation.Add("activate original window");
                }
            }
            if (!focus) return;
            var keyboard = new NativeUiaKeyboard(windows);
            var state = keyboard.Read(target, new string[0], r, text);
            if (state.Foreground && state.Ready) return;
            r.Check();
            preparation.Add("focus original control");
            r.Effect = true;
            keyboard.Focus(state, r);
            for (int attempt = 0; attempt < 20; attempt++)
            {
                state = keyboard.Read(target, new string[0], r, text);
                if (state.Foreground && state.Ready) return;
                r.Wait(15);
            }
        }

        void INativeForegroundWindow.Check(Dictionary<string, object> target, bool focus, bool text, bool pointer, Request r)
        {
            var window = windows.Validate(target, r).Native;
            if (focus)
            {
                var state = new NativeUiaKeyboard(windows).Read(target, new string[0], r, text);
                if (!state.Foreground || !state.Ready)
                    throw new Failure("input_unavailable", "the selected control lost keyboard focus");
            }
            r.Check();
            var front = Native.GetForegroundWindow();
            if (pointer ? !Native.PointerForeground(window.Handle, front) : window.Handle != front)
                throw new Failure("input_unavailable", "the original window is not in the foreground");
        }

        NativePointerPoint INativeForegroundWindow.Point(Dictionary<string, object> target, object pixel, Request r)
        {
            var point = Locate(target, pixel, r, false);
            var window = windows.Validate(target, r).Native;
            var hit = Native.WindowFromPoint(new Native.POINT { X = point.X, Y = point.Y });
            if (!Native.Inside(window.Handle, hit))
                throw new Failure("input_unavailable", "another window receives the requested point");
            return point;
        }

        public bool CursorAt(NativePointerPoint requested)
        {
            Native.POINT current;
            return Native.GetCursorPos(out current) && current.X == requested.X && current.Y == requested.Y;
        }

        public Action<Request> WheelMovePacing(NativePointerPoint requested)
        {
            Native.POINT before;
            if (!Native.GetCursorPos(out before)) return null;
            var destination = Native.WindowFromPoint(new Native.POINT { X = requested.X, Y = requested.Y });
            if (!NativePointer.PaceWheelAcrossWindows(CurrentWheelRouting(), Native.WindowFromPoint(before), destination))
                return null;
            return r =>
            {
                // WM_NULL can establish that a previously busy GUI thread is responding again.
                // A sent message can precede queued input, so allow the thread a scheduling turn
                // afterwards. This is optional pacing, never a window-identity or delivery test.
                while (true)
                {
                    r.Check();
                    UIntPtr reply;
                    uint slice = (uint)Math.Max(1, Math.Min(60, r.Deadline - Wire.Now));
                    // A short, real remote timeout is retryable within the original request.
                    // Omit SMTO_ABORTIFHUNG so a hung queue cannot repeatedly return early.
                    Native.SetLastError(0);
                    if (Native.SendMessageTimeoutRaw(destination, 0, IntPtr.Zero, IntPtr.Zero, 1 | 32,
                                                     slice, out reply) != IntPtr.Zero) break;
                    if (Marshal.GetLastWin32Error() != 1460) return;
                }
                r.Wait(16);
            };
        }

        public int Send(NativePointerEvent[] events)
        {
            var inputs = events
                             .Select(e => new Native.INPUT {
                                 Type = 0,
                                 Data = new Native.UNION { Mouse = new Native.MOUSE { X = e.X, Y = e.Y, Flags = e.Flags,
                                                                                      Data = unchecked((uint)e.Data) } }
                             })
                             .ToArray();
            return (int)Native.SendInput((uint)inputs.Length, inputs, Marshal.SizeOf(typeof(Native.INPUT)), globalInputAllowed);
        }
    }
}
