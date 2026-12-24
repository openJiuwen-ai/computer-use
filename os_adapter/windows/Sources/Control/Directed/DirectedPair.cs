// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;

namespace ComputerUse.Windows
{
    // Lives in the SDK's independent input owner, never in the application.
    // Only a reserved button or key can be pressed. The caller cannot supply
    // an arbitrary window message, a new HWND for MOVE, or a second UP.
    internal sealed class DirectedPair
    {
        [DllImport("user32.dll", EntryPoint = "PostMessageW", SetLastError = true)]
        static extern bool PostMessage(IntPtr window, uint message, IntPtr value, IntPtr data);

        [DllImport("user32.dll", EntryPoint = "SendNotifyMessageW", SetLastError = true)]
        static extern bool SendNotifyMessage(IntPtr window, uint message, IntPtr value, IntPtr data);

        readonly Window root, original;
        readonly uint thread;
        readonly Func<bool> owner;
        readonly Action<DirectedDeadline> beforeButton;
        readonly uint down, up;
        readonly int value, data, modifiers;
        int? frameHit;
        readonly bool key, queued, held, wheel;
        bool localEntry, skipBorrow;
        readonly bool accelerator;
        DirectedModifiers keyEdges;
        internal bool AcceleratorPosted { get; private set; }
        internal string ModifierDelivery { get; private set; }
        Native.POINT start;
        System.Drawing.Rectangle? anchor;
        Window capture;
        NativeDesktopEvents.CaptureToken captureToken;
        readonly DirectedActivation activation;
        internal readonly DirectedMenu Menu;
        DirectedQueueState state;
        DirectedDragHandoff handoff;
        DragCaptureTransfer transfer;
        internal string NestedCancellation { get; private set; }
        bool pressed, closed, unacknowledged, pendingMouseUp, captureSampled, everCaptured, moved;
        internal readonly string Id;
        internal readonly double Deadline;
        internal readonly bool NeedsHandoff, Pasting;
        internal readonly bool QueuedButtons;

        internal bool OwnsPaste(Window window)
        {
            original.Validate();
            return Pasting && window.Handle == original.Handle && window.Generation == original.Generation;
        }

        internal static Window Bind(Dictionary<string, object> record)
        {
            Wire.Keys(record, "handle,pid,started");
            var handle = new IntPtr(Int64.Parse(Wire.Str(record, "handle")));
            var window = new Window {
                Handle = handle, Pid = (uint)Wire.Num(record, "pid", 1, UInt32.MaxValue, true),
                Started = Int64.Parse(Wire.Str(record, "started")), Generation = Native.Generation(handle)
            };
            window.Validate();
            return window;
        }

        internal DirectedPair(Dictionary<string, object> command, bool recoveryOnly = false,
                              Action<DirectedDeadline> beforeButton = null)
        {
            this.beforeButton = beforeButton;
            Id = Wire.Str(command, "id");
            root = Bind(Wire.Object(command["root"]));
            original = Bind(Wire.Object(command["source"]));
            uint pid;
            thread = Native.GetWindowThreadProcessId(original.Handle, out pid);
            if (thread == 0 || pid != original.Pid)
                throw new Failure("input_unavailable", "cannot track the original input queue");
            string kind = Wire.Str(command, "kind");
            Pasting = kind == "documentPaste" || kind == "pasteKey";
            key = kind == "key" || kind == "documentKey" || Pasting;
            if (kind == "menu")
            {
                if (original.Handle != root.Handle) throw new Failure("invalid_request", "menu needs its owning window");
                if (command.ContainsKey("popup"))
                {
                    var popup = Wire.Object(command["popup"]);
                    Wire.Keys(popup, "site,menu");
                    var site = new IntPtr(Int64.Parse(Wire.Str(popup, "site")));
                    var menu = new IntPtr(Int64.Parse(Wire.Str(popup, "menu")));
                    var frame = DirectedMenu.ExistingOwner(root, site, menu);
                    if (frame == null) throw new Failure("input_unavailable", "the original menu loop is no longer active");
                    root = original = frame;
                    Menu = new DirectedMenu(root, thread, site, menu);
                }
                else Menu = new DirectedMenu(root, thread);
                activation = new DirectedActivation(root, thread, menu: true);
            }
            else if (kind == "documentKey" || kind == "documentText" || kind == "documentPaste")
            {
                if (original.Handle != root.Handle || !Native.BackgroundDocumentSource(root.Handle))
                    throw new Failure("input_unavailable", "the original background document source changed");
                activation = new DirectedActivation(root, thread);
            }
            wheel = kind == "wheel";
            const string common = "op,id,root,source,kind,expires";
            if (key)
            {
                Wire.Keys(command, common + ",code,data,queued,modifiers", "accelerator");
                value = (int)Wire.Num(command, "code", 1, 254, true);
                data = (int)Wire.Num(command, "data", 0, Int32.MaxValue, true);
                queued = Wire.Bool(command, "queued");
                modifiers = (int)Wire.Num(command, "modifiers", 0, QueueModifiers.All, true);
                accelerator = command.ContainsKey("accelerator") && Wire.Bool(command, "accelerator");
                down = QueueModifiers.SystemKey(modifiers) ? 0x104u : 0x100u;
                up = down + 1;
                if (Pasting ? queued || modifiers != 2 || value != 'V' :
                    modifiers != 0 && (queued || !NativeKeys.IsPrimary(value)))
                    throw new Failure("invalid_request", "the chord needs a supported synchronous receiver");
            }
            else if (Menu != null) Wire.Keys(command, common, "popup");
            else if (activation != null) Wire.Keys(command, common);
            else if (wheel)
            {
                Wire.Keys(command, common + ",delta,x,y", "horizontal,frame");
                down = command.ContainsKey("horizontal") && Wire.Bool(command, "horizontal") ? 0x020eu : 0x020au;
                value = (int)Wire.Num(command, "delta", -360, 360, true);
                start = Point(command);
                localEntry = NativeClientPoint.NeedsCapturedEntry(original.Handle);
                if (value == 0) throw new Failure("invalid_request", "wheel delta must be nonzero");
            }
            else
            {
                Wire.Keys(command, common + ",press,x,y", "queuedButtons,frameHit,frame");
                held = kind == "drag";
                down = (uint)Wire.Num(command, "press", 0x201, 0x209, true);
                switch (down)
                {
                    case 0x201: case 0x203: value = 1; up = 0x202; break;
                    case 0x204: case 0x206: value = 2; up = 0x205; break;
                    case 0x207: case 0x209: value = 16; up = 0x208; break;
                    default: throw new Failure("invalid_request", "invalid directed button");
                }
                if (held ? down != 0x201 : kind != "click")
                    throw new Failure("invalid_request", "invalid directed gesture");
                start = Point(command);
                if (command.ContainsKey("frameHit"))
                {
                    if (original.Handle != root.Handle)
                        throw new Failure("invalid_request", "a frame gesture must retain the original window");
                    frameHit = (int)Wire.Num(command, "frameHit", Int32.MinValue, Int32.MaxValue, true);
                }
                localEntry = !frameHit.HasValue && NativeClientPoint.NeedsCapturedEntry(original.Handle);
            }
            if (command.ContainsKey("frame"))
            {
                var box = Wire.Object(command["frame"]);
                anchor = new System.Drawing.Rectangle(
                    (int)Wire.Num(box, "x", Int32.MinValue, Int32.MaxValue, true),
                    (int)Wire.Num(box, "y", Int32.MinValue, Int32.MaxValue, true),
                    (int)Wire.Num(box, "width", 1, Int32.MaxValue, true),
                    (int)Wire.Num(box, "height", 1, Int32.MaxValue, true));
            }
            // Native controls can establish their own capture as soon as
            // DOWN enters the application. Waiting to observe capture after
            // DOWN would expose the same user-UP race as borrowed capture.
            NeedsHandoff = held && Native.GetForegroundWindow() != root.Handle &&
                Native.IsWindowVisible(root.Handle) && !Native.IsIconic(root.Handle);
            owner = held || Menu != null ? NativeDesktopEvents.ObserveHeldOwner(root.Handle) :
                                           NativeDesktopEvents.ObserveOwner(root.Handle);
            // The standby is constructed before the owner is ready. Only
            // the owner starts the one-shot lease when it accepts reserve.
            int pairMs = DirectedReservation.PairMs + (recoveryOnly ? DirectedReservation.SetupMs : 0);
            int lifetime = held || Menu != null ? 62500 : Document && !key ? 120000 : pairMs;
            Deadline = Math.Min(NativeDragSession.Uptime + lifetime, Wire.Num(command, "expires", 0, Double.MaxValue));
            if (!key && !wheel && activation == null && Native.GetForegroundWindow() != root.Handle)
                captureToken = NativeDesktopEvents.WatchCapture(held, IntPtr.Zero, root.Handle, thread);
            if (recoveryOnly) return;
            Validate();
            if (!key && activation == null && !frameHit.HasValue) RequireInitialHit();
            // A queued edge has no synchronous capture-transfer boundary.
            // Reserve it only for a single client surface, never switch modes
            // between DOWN and UP, and keep captured entry intact.
            QueuedButtons = frameHit.HasValue || command.ContainsKey("queuedButtons") && Wire.Bool(command, "queuedButtons") &&
                down == 0x201 && !localEntry && original.Handle == root.Handle &&
                Native.GetForegroundWindow() != root.Handle && Native.GetWindow(original.Handle, 5) == IntPtr.Zero;
        }

        internal bool Document { get { return activation != null && Menu == null; } }
        // Clipboard restoration happens after UP in the same reservation.
        // The owner and the recovery channel must retire it at the same edge.
        internal bool EndsOnUp { get { return !Document && !Pasting; } }
        internal bool Ended { get { return closed && EndsOnUp; } }
        internal bool CleanupRunning { get { return handoff != null && handoff.Running; } }
        internal bool Single { get { return wheel; } }
        internal bool LocalEntry { get { return localEntry; } }
        bool captureExposed;
        bool ForegroundCapture()
        {
            if (captureExposed) return true;
            if (!NeedsHandoff || !pressed || closed || !captureSampled || capture == null || state == null ||
                captureToken == null || captureToken.Ended || Native.GetForegroundWindow() != root.Handle) return false;
            Native.GUI gui;
            Native.POINT p;
            if (!TryQueue(out gui) || gui.Capture != capture.Handle || gui.Active != root.Handle ||
                captureToken.ReplacedBy(gui.Capture) || !Native.GetCursorPos(out p)) return false;
            // A real MOVE belongs to this foreground queue's existing
            // capture even before hit testing reflects the new Z order.
            // A foreground change alone, or a failed query, never revokes.
            Native.RECT bounds;
            captureExposed = Native.GetWindowRect(root.Handle, out bounds) && bounds.Box.Contains(p.X, p.Y);
            return captureExposed;
        }
        internal bool TakenOver
        {
            get {
                return ForegroundCapture() || handoff != null && handoff.Requested || !owner() ||
                       Menu != null && Menu.UserPoint;
            }
        }
        static Native.POINT Point(Dictionary<string, object> command)
        {
            return new Native.POINT { X = (int)Wire.Num(command, "x", Int32.MinValue, Int32.MaxValue, true),
                                      Y = (int)Wire.Num(command, "y", Int32.MinValue, Int32.MaxValue, true) };
        }
        void Check(Window window)
        {
            window.Validate();
            uint pid;
            if (!Native.Inside(root.Handle, window.Handle) || window.Pid != original.Pid ||
                Native.GetWindowThreadProcessId(window.Handle, out pid) != thread || pid != original.Pid)
                throw new NativeWindowEnded("the input receiver left its original thread or surface");
            NativeInputAccess.RequireWindow(window.Handle);
        }
        void Validate()
        {
            root.Validate();
            Check(original);
            if (closed || NativeDragSession.Uptime >= Deadline)
                throw new Failure("deadline_exceeded", "directed input lease ended");
            CheckOwnership();
            NativeDesktopState.RequireInput();
        }
        void CheckOwnership()
        {
            if (TakenOver) throw new InputTakenOver();
        }
        bool TryQueue(out Native.GUI gui)
        {
            gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            return Native.GetGUIThreadInfo(thread, ref gui);
        }
        Native.GUI Queue()
        {
            Native.GUI gui;
            if (!TryQueue(out gui))
                throw new Failure("input_unavailable", "the original input queue is unavailable");
            return gui;
        }
        Window Hit(Native.POINT point)
        {
            var recipient = NativeClientPoint.Receiver(root, point, new Request(CancellationToken.None, 100));
            Check(recipient);
            return recipient;
        }
        void ProjectStart()
        {
            if (!anchor.HasValue || pressed) return;
            var current = Native.Bounds(root.Handle);
            start = NativeClientPoint.Project(start, anchor.Value, current);
            anchor = current;
        }
        void RequireInitialHit(bool entered = false)
        {
            ProjectStart();
            // The handoff can be prepared before a non-client drag too.
            // Its hit is refreshed on the frame immediately before DOWN.
            if (!frameHit.HasValue && Hit(start).Handle != original.Handle)
                throw new Failure("input_unavailable", "the pressed point no longer belongs to the original receiver");
            CheckPressQueue(entered);
        }

        void CheckPressQueue(bool entered)
        {
            Native.GUI gui;
            bool known = TryQueue(out gui);
            if (QueueRecipient.PointerConflict(known ? (IntPtr?)gui.Capture : null,
                    known && (gui.MenuOwner != IntPtr.Zero || gui.MoveSize != IntPtr.Zero),
                    entered ? original.Handle : IntPtr.Zero))
                throw new DirectedNotSent("input_unavailable", "the target queue already owns another pointer interaction");
        }

        void CheckContinuation()
        {
            Native.GUI gui;
            if (!TryQueue(out gui)) return;
            if (QueueRecipient.PointerConflict(gui.Capture, false, capture == null ? IntPtr.Zero : capture.Handle) ||
                Replaced(gui.Capture))
                throw new DirectedNotSent("input_unavailable", "capture changed before directed input");
        }

        // A synchronous transfer during DOWN or MOVE belongs to that step.
        // Once the step returns, a new capture cannot be attributed to it
        // just because a later command finds the same window or UI thread.
        internal string LastCapture { get { return capture == null ? "0" : capture.Handle.ToInt64().ToString(); } }
        internal void RememberCapture(IntPtr handle, double remaining)
        {
            // A confirmed empty queue is evidence too. A claim made after
            // this reply has no connection to the previous DOWN or MOVE.
            captureSampled = true;
            if (handle == IntPtr.Zero)
            {
                captureToken = null;
                return;
            }
            NativeDesktopEvents.DrainCapture(remaining);
            if (captureToken != null && TakenOver)
            {
                // A new capture can already be in place when the current DOWN
                // or MOVE returns. Retain the pre-takeover lifetime instead of
                // promoting that new interaction to our cancellation target.
                if (captureToken.ReplacedBy(handle)) CaptureUnknown = true;
            }
            else captureToken = NativeDesktopEvents.WatchCapture(held, handle, root.Handle);
            everCaptured = true;
            if (state != null && state.Captured) state.CaptureToken = captureToken;
        }

        bool Replaced(IntPtr handle)
        {
            return captureSampled && handle != IntPtr.Zero &&
                   (captureToken == null || captureToken.ReplacedBy(handle));
        }

        // If a background DOWN never had capture, an empty queue during
        // activation proves nothing about cancellation. The target may still
        // be handling WM_ACTIVATE. We cannot address a new user interaction
        // to find out. A previously observed capture ending is different.
        bool UnconfirmedHandoff
        {
            get { return held && captureSampled && !everCaptured && TakenOver; }
        }

        Window Captured(IntPtr handle)
        {
            if (handle == IntPtr.Zero) { capture = null; return null; }
            // Capture can transfer while the application processes any event.
            // A missing/foreign binding never authorizes sending to the desktop.
            if (capture == null || capture.Handle != handle)
                capture = handle == original.Handle ? original : root.BindReceiver(handle);
            Check(capture);
            return capture;
        }

        // Query the application's real thread, including capture transfer or
        // early release. Re-hit only inside the retained client surface.
        Window Resolve(Native.POINT point)
        {
            Native.GUI gui;
            if (!TryQueue(out gui))
            {
                var retained = capture ?? original;
                Check(retained);
                if (captureToken != null && captureToken.Ended && capture != null)
                    throw new DirectedNotSent("input_unavailable", "the original capture ended before the next event");
                return retained;
            }
            var handle = gui.Capture;
            if (Replaced(handle))
                throw new DirectedNotSent("input_unavailable", "application capture changed between directed steps");
            var current = Captured(handle);
            if (current != null) return current;
            // The directed drag binds its source. Crossing another child is
            // not a transfer. Only an observed capture followed by release
            // returns routing to hit testing within the original window.
            if (held && !everCaptured) return original;
            var hit = Hit(point);
            if (!held && hit.Handle != original.Handle)
                throw new Failure("input_unavailable", "the original click receiver changed after DOWN");
            return hit;
        }

        void Emit(Window window, uint message, int argument, IntPtr parameter, int timeout)
        {
            UIntPtr unused;
            if (Native.SendMessageTimeoutRaw(window.Handle, message, new IntPtr(argument), parameter,
                                             1 | 2 | 32, (uint)timeout, out unused) == IntPtr.Zero)
                throw new Failure("execution_unknown", "directed input was not acknowledged; do not replay");
        }

        // Leave room within the 500 ms button budget for observing dispatch
        // and for a response to reach the caller. A queued message cannot be
        // removed by this sender after a timeout.
        const int QueueTurnMs = 240;
        static bool Responsive(Window window, int timeout)
        {
            UIntPtr ignored;
            return timeout > 0 && Native.SendMessageTimeoutRaw(window.Handle, 0, IntPtr.Zero, IntPtr.Zero,
                1 | 2 | 32, (uint)Math.Min(timeout, QueueTurnMs), out ignored) != IntPtr.Zero;
        }

        // A sent button can follow a different path even with identical
        // parameters. Queue acceptance is not a WindowProc acknowledgement.
        void QueueButton(Window window, bool release, IntPtr parameter, int timeout)
        {
            double until = NativeDragSession.Uptime + Math.Min(timeout, QueueTurnMs);
            // Tracking can have ended while the physical pointer stayed
            // outside the window. Re-enter at the release point with the
            // already neutral button mask. Do not add another pressed MOVE.
            if (release && moved && !SendNotifyMessage(window.Handle, 0x200, IntPtr.Zero, parameter))
                throw RejectedButton(release, "could not notify the directed drag endpoint");
            if (!PostMessage(window.Handle, release ? up : down, release ? IntPtr.Zero : new IntPtr(value), parameter))
                throw RejectedButton(release, "the original window queue did not accept the button message",
                                     notified: release && moved);
            bool expectRelease = release && capture != null;
            double observe = expectRelease ? until : Math.Min(until, NativeDragSession.Uptime + 40);
            do
            {
                if (TakenOver) throw new InputTakenOver();
                Native.GUI gui;
                if (!TryQueue(out gui))
                {
                    // The queued edge has already been submitted. An unknown
                    // observation must not truncate an otherwise valid pair.
                    if (!expectRelease) return;
                    Thread.Sleep(1);
                    continue;
                }
                var current = gui.Capture;
                if (release && expectRelease && current == IntPtr.Zero) return;
                if (!release && current == window.Handle) break;
                if (current != IntPtr.Zero && current != window.Handle)
                    throw new Failure("execution_unknown", "capture changed during queued button dispatch");
                Thread.Sleep(1);
            } while (NativeDragSession.Uptime < observe);
            if (expectRelease)
                throw new Failure("execution_unknown", "the queued release did not end the original capture in time");
            // A handler can take capture, then keep consulting the button
            // state. Do not clear it as soon as capture appears. A queue
            // turn also allows a non-capturing window to continue the pair.
            // A nested pump can answer, so this does not prove consumption.
            Responsive(window, (int)(until - NativeDragSession.Uptime));
        }

        Failure RejectedButton(bool release, string detail, bool notified = false)
        {
            // Only an explicit rejection can undo the tentative send flags.
            // A rejected UP still owes cancellation of the accepted DOWN.
            // A rejected DOWN never authorizes WM_CANCELMODE.
            detail += " (Win32 " + Marshal.GetLastWin32Error() + ")";
            closed = pendingMouseUp = unacknowledged = false;
            pressed = release;
            if (notified) return new Failure("execution_unknown", detail + " after a drag endpoint notification");
            return new DirectedNotSent("input_unavailable", detail);
        }

        internal bool PostedPoint { get; private set; }

        void Pointer(Window window, uint message, int argument, IntPtr parameter, Native.POINT point, int timeout,
                     DirectedDeadline command, Action sending = null)
        {
            // Flushing the recovery notice and preparing the queue can
            // take time. Do not commit release flags before these checks.
            if (TakenOver) throw new InputTakenOver();
            bool queueEdge = QueuedButtons && (message == down || message == up);
            var preparation = MessagePointPreparation.Skipped;
            if (queueEdge && (message == down || !moved))
            {
                // Retrieving the posted button replaces the last MSG.pt.
                // A preceding thread marker would be visible to filters but
                // cannot supply the button position. Only the sent endpoint
                // of a moving drag still needs a position on release.
                if (Responsive(window, Math.Min(35, command.Remaining(NativeDragSession.Uptime, timeout))))
                    preparation = MessagePointPreparation.Waited;
            }
            else
            {
                preparation = DirectedMessagePoint.Prepare(root, window, point, message == 0x200 ? argument : 0,
                    command.Remaining(NativeDragSession.Uptime, timeout), initialPress: message == down && !wheel,
                    beforePost: () => {
                        command.Remaining(NativeDragSession.Uptime, timeout);
                        if (TakenOver) throw new InputTakenOver();
                        if (message == down) CheckPressQueue(localEntry);
                        else if (sending != null) CheckContinuation();
                    });
            }
            PostedPoint = preparation == MessagePointPreparation.Posted;
            if (preparation != MessagePointPreparation.Skipped)
            {
                // The pump can move or replace the receiver or yield to a
                // user between preparation and the addressed mouse message.
                Validate();
                if (window != original) Check(window);
                if (message == down)
                {
                    RequireInitialHit(localEntry);
                    point = start;
                }
                if (wheel)
                    parameter = NativeClientPoint.Pack(point.X, point.Y);
                else
                {
                    var client = NativeClientPoint.Client(window.Handle, point);
                    parameter = NativeClientPoint.Pack(client.X, client.Y);
                }
            }
            if (sending != null && !wheel && message != up && Borrowed) state.BeforeButtonEvent(command);
            if (TakenOver) throw new InputTakenOver();
            timeout = command.Remaining(NativeDragSession.Uptime, timeout);
            if (sending != null) sending();
            if (queueEdge) QueueButton(window, message == up, parameter, timeout);
            else
            {
                if (held && message == 0x200 && pressed && capture != null && capture.Handle == window.Handle)
                {
                    transfer = new DragCaptureTransfer(window.Handle, thread);
                    NativeDesktopEvents.PendingMove = transfer;
                }
                Emit(window, message, argument, parameter, timeout);
                EndTransfer();
            }
        }

        void EndTransfer()
        {
            if (transfer == null) return;
            if (NativeDesktopEvents.PendingMove == transfer) NativeDesktopEvents.PendingMove = null;
            transfer = null;
        }
        [DllImport("user32.dll")] static extern uint MapVirtualKeyW(uint key, uint mode);

        void Modifier(int code, bool release, int timeout)
        {
            Check(original);
            int scan = (int)(MapVirtualKeyW((uint)code, 4) & 255);
            bool system = code == 18 && QueueModifiers.SystemKey(modifiers);
            int data = 1 | scan << 16 | (code == 91 ? 1 << 24 : 0);
            if (release) data |= unchecked((int)0xc0000000);
            Emit(original, (system ? 0x104u : 0x100u) + (release ? 1u : 0u), code, new IntPtr(data), timeout);
        }

        void EndModifiers()
        {
            if (keyEdges != null)
                keyEdges.Release(code => Modifier(code, true, 100));
        }

        void Key(bool release, int timeout)
        {
            uint message = release ? up : down;
            int bits = release ? data | unchecked((int)0xc0000000) : data;
            try
            {
                if (!release && modifiers != 0)
                {
                    if (Borrowed)
                    {
                        ModifierDelivery = "SetKeyboardState";
                        AcceleratorPosted = accelerator && !Pasting;
                    }
                    else
                    {
                        // No queue association. Send modifier edges to the
                        // original procedure, never an unmodified CHAR. The
                        // receiver's key-state queries are not guaranteed.
                        ModifierDelivery = "Directed modifier messages (queue state unavailable)";
                        keyEdges = new DirectedModifiers(modifiers);
                        pressed = false;
                        keyEdges.Press(code => Native.GetForegroundWindow() == root.Handle &&
                            DirectedQueueState.PhysicalKeyDown(code), code => Modifier(code, false, Math.Min(80, timeout)));
                        CheckOwnership();
                        Check(original);
                        pressed = true;
                    }
                }
                if (!queued && !AcceleratorPosted)
                    Emit(original, message, value, new IntPtr(bits), timeout);
                else if (!PostMessage(original.Handle, message, new IntPtr(value), new IntPtr(bits)))
                {
                    int error = Marshal.GetLastWin32Error();
                    if (!release) pressed = false;
                    throw new DirectedNotSent("input_unavailable", "the original key queue rejected the message (Win32 " + error + ")");
                }
                else if (AcceleratorPosted)
                {
                    // TranslateAccelerator runs in the application's message
                    // loop. Keep the projected modifiers across a pump turn.
                    // A returned WM_NULL does not prove command consumption.
                    int wait = Math.Min(timeout, release ? 12 : 38);
                    if (wait > 0) Thread.Sleep(wait);
                    Responsive(original, Math.Min(30, timeout - wait));
                }
            }
            finally { if (release) EndModifiers(); }
        }

        int StateKey { get { return wheel ? 0 : key ? value : value == 16 ? 4 : value; } }

        // The parent never dispatches another DOWN or a mouse UP. A missing
        // reply to an already-entered key release cannot justify another UP.
        internal void Recover(bool entered, bool acknowledged, bool releasing, bool borrowed)
        {
            if (Menu != null) Menu.Cancel();
            else if (!Document || key) RecoverPair(entered, acknowledged, releasing, borrowed);
        }

        // Recovery copies never dispatch a pointer event. They can release
        // only a bit the sender subsequently reported as borrowed.
        internal void PrepareRecovery()
        {
            if (state != null || key || wheel || frameHit.HasValue || activation != null || TakenOver) return;
            state = DirectedQueueState.Start(original, thread, StateKey, 0, Deadline, button: true, standby: true);
        }
        internal bool CloseRecovery(bool balance = false)
        {
            var standby = state;
            state = null;
            return standby != null && standby.EndStandby(balance);
        }
        void RecoverPair(bool entered, bool acknowledged, bool releasing, bool borrowed)
        {
            root.Validate();
            Check(original);
            var handle = key ? IntPtr.Zero : Queue().Capture;
            // A replacement capture does not own our borrowed button bit.
            // Balance only that bit on an inactive queue. Never send
            // WM_CANCELMODE to the newly claimed capture.
            CaptureUnknown |= acknowledged && (Replaced(handle) || !releasing && UnconfirmedHandoff);
            bool captured = !CaptureUnknown && Captured(handle) != null;
            // A synchronous key has no capture token. If its borrowed bit was
            // armed immediately before DOWN, balance it on this receiver only.
            unacknowledged = entered && !acknowledged && !queued && !releasing;
            pendingMouseUp = releasing && captured;
            pressed = captured || (acknowledged || unacknowledged && (borrowed || !key)) && !releasing && !TakenOver;
            try
            {
                if (!queued && borrowed && !CloseRecovery(balance: true) && !TakenOver)
                    DirectedQueueState.Recover(original, thread, StateKey, modifiers);
            }
            finally { if (!CaptureUnknown) Abort(); }
        }
        internal bool Borrowed { get { return state != null && state.Applied; } }

        bool SelectionOwnsPress()
        {
            if (key || value != 1) return false;
            var request = new Request(CancellationToken.None, 125);
            // With a non-empty native edit selection, a pressed queue bit can
            // make DOWN wait for a real drag before returning. Preserve the
            // WM_* button mask and let the edit manage its capture instead.
            try
            {
                var family = NativeCharacterWin32.ClassEvidence(original.Handle, request);
                if (!family.Edit && !family.RichEdit20) return false;
                var selected = NativeSelectionInsertWin32.Selection(original.Handle, request);
                return selected.Start != selected.End;
            }
            catch (Failure) { return true; } // No positive evidence for changing the queue.
        }

        void Approach(DirectedDeadline command)
        {
            Validate();
            RequireInitialHit(true);
            // On a shared surface, a previous MOVE at the exact DOWN point
            // can leave the logical mouse over no control. Approach from
            // inside the same client. The application hit-tests DOWN at the
            // requested point. No button is down during this move.
            var neighbors = new[] {
                new Native.POINT { X = start.X - 1, Y = start.Y },
                new Native.POINT { X = start.X + 1, Y = start.Y },
                new Native.POINT { X = start.X, Y = start.Y - 1 },
                new Native.POINT { X = start.X, Y = start.Y + 1 }
            };
            foreach (var p in neighbors)
            {
                try { if (Hit(p).Handle != original.Handle) continue; }
                catch (Failure e) { if (e.Code == "input_unavailable") continue; throw; }
                var client = NativeClientPoint.Client(original.Handle, p);
                var packed = NativeClientPoint.Pack(client.X, client.Y);
                Validate();
                Pointer(original, 0x200, 0, packed, p, 150, command);
                return;
            }
            throw new Failure("input_unavailable", "no approach point in the original mouse receiver");
        }

        void DirectEntry()
        {
            // Association/capture was optional. Its lease has already been
            // released. Recheck both the owner and recipient without it.
            localEntry = false;
            skipBorrow = true;
            Validate();
            RequireInitialHit();
        }

        void PrepareState(bool first, bool end, DirectedDeadline limit)
        {
            if (first && localEntry)
            {
                if (state == null || !state.Captured)
                    throw new Failure("input_unavailable", "the original mouse surface was not prepared");
                state = PointerEntry.TryCapture(() => {
                    var lease = state;
                    state = null;
                    try
                    {
                        lease.Activate();
                        if (!wheel && !lease.Applied)
                            throw new Failure("input_unavailable", "isolated mouse state unavailable");
                        return lease;
                    }
                    catch { lease.Dispose(); throw; }
                }, DirectEntry);
            }
            else if (first && !queued && !skipBorrow)
            {
                // A wheel has no DOWN. A native selection can also own
                // its press. Both still need a neutral modifier view.
                bool neutral = wheel || SelectionOwnsPress();
                if (!neutral || DirectedQueueState.ForegroundModifiers)
                {
                    if (!neutral && !key && captureToken != null) beforeButton(limit);
                    try
                    {
                        // Posted accelerators still need the modifier bit in
                        // the receiver's key table. A foreground window cannot
                        // use the inactive-queue lease, so borrow that table
                        // only for the addressed accelerator chord.
                        if (key && accelerator && !Pasting)
                            state = DirectedQueueState.StartForegroundAccelerator(original, thread, StateKey, modifiers, Deadline);
                        if (state == null)
                            state = DirectedQueueState.Start(original, thread, neutral ? 0 : StateKey, modifiers, Deadline,
                                                             button: !neutral && !key);
                    }
                    catch (Failure error)
                    {
                        if (error is InputTakenOver || error.Code != "input_unavailable") throw;
                        // The state lease has finished its cleanup. The addressed
                        // messages are independently usable without that lease.
                        Validate();
                    }
                }
            }
            // The synchronous queue projects Alt as well as Shift and Ctrl.
            // Queued keys still run outside that state interval.
            if (end && state != null) state.Release();
            if (TakenOver) throw new InputTakenOver();
        }

        internal object Prepare(Dictionary<string, object> command, double until, Func<bool> connected)
        {
            Wire.Keys(command, "op,id");
            if (activation != null)
            {
                Validate();
                if (Menu != null && Menu.Continuing)
                    return Wire.Obj("activated", false, "repositioned", false, "menuFocus", null);
                bool notified = false;
                bool repositioned = activation.Begin((int)Math.Max(1, Math.Min(300, until - NativeDragSession.Uptime)), () => {
                    if (!connected() || NativeDragSession.Uptime >= until)
                        throw new Failure("input_unavailable", "preparation ended before local activation");
                    Validate();
                    notified = true;
                }, CheckOwnership);
                Validate();
                return Wire.Obj("activated", notified, "repositioned", repositioned, "menuFocus", activation.MenuFocus);
            }
            if (!localEntry && !NeedsHandoff || pressed || state != null || handoff != null)
                throw new Failure("invalid_request", "invalid directed preparation transition");
            Validate();
            RequireInitialHit();
            bool shown = false;
            if (NeedsHandoff)
            {
                // Cold cancellation code can lose the first foreground
                // handoff to a MOVE generated by activation. Prepare just
                // these two delegates before the application can own DOWN.
                System.Runtime.CompilerServices.RuntimeHelpers.PrepareDelegate(new Action<bool>(Cancel));
                System.Runtime.CompilerServices.RuntimeHelpers.PrepareDelegate(new Action(Abort));
                handoff = new DirectedDragHandoff(root, Deadline, connected);
                shown = handoff.Show(until, owner);
                Validate();
                RequireInitialHit();
            }
            if (!connected() || NativeDragSession.Uptime >= until)
                throw new Failure("input_unavailable", "directed preparation ended before capture");
            if (!localEntry) return Wire.Obj("shown", shown, "point", false);
            var limit = new DirectedDeadline(Math.Min(until, Deadline), connected);
            if (!wheel && !DirectedQueueState.WaitForButtonOwner(thread, StateKey))
            {
                DirectEntry();
                return Wire.Obj("entryEffect", "notInvoked", "shown", shown, "point", false);
            }
            if (!wheel) beforeButton(limit);
            string effect = "notInvoked";
            state = PointerEntry.TryCapture(() => DirectedQueueState.Start(original, thread, StateKey, modifiers,
                Deadline, () => {
                    effect = "possible";
                    Approach(limit);
                    effect = "invoked";
                }, button: !wheel, capturing: () => effect = "possible"), DirectEntry);
            if (state != null) RequireInitialHit(true);
            return Wire.Obj("entryEffect", effect, "shown", shown, "point", PostedPoint);
        }

        internal object SelectMenu(Dictionary<string, object> command, double until, Func<bool> connected)
        {
            if (Menu == null) throw new Failure("invalid_request", "no menu session for this input");
            until = Math.Min(until, NativeDragSession.Uptime + 1100);
            var popup = Menu.Send(command, () => {
                if (!connected() || NativeDragSession.Uptime >= until)
                    throw new Failure("execution_unknown", "the menu transition was not confirmed");
                Validate();
            });
            return popup.ToInt64().ToString();
        }

        void FrameButton(Dictionary<string, object> command, bool first, bool end, int timeout,
                         Action<DirectedPair> entering, DirectedDeadline limit)
        {
            // A synchronous non-client DOWN can enter a modal menu/move
            // loop. Keep all three edges on the original window's queue.
            if (first)
            {
                ProjectStart();
                frameHit = PointerFrame.Refresh(frameHit, NativeClientPoint.FrameHit(root.Handle, start, timeout));
            }
            var target = root;
            var position = first || !held ? start : Point(command);
            var region = frameHit;
            if (!first)
            {
                Native.GUI gui;
                if (TryQueue(out gui) && gui.Capture != IntPtr.Zero && Native.Inside(root.Handle, gui.Capture))
                {
                    if (Replaced(gui.Capture))
                        throw new DirectedNotSent("input_unavailable", "frame gesture capture was replaced");
                    target = Captured(gui.Capture);
                    if (held && !captureSampled)
                        RememberCapture(gui.Capture, limit.ObservationBudget(NativeDragSession.Uptime));
                    region = null;
                }
                else if (held)
                {
                    region = Native.Bounds(root.Handle).Contains(position.X, position.Y)
                        ? NativeClientPoint.FrameHit(root.Handle, position, timeout) : (int?)0;
                    if (region == PointerFrame.Pending) region = frameHit;
                }
            }
            var point = region.HasValue ? position : NativeClientPoint.Client(target.Handle, position);
            var parameter = NativeClientPoint.Pack(point.X, point.Y);
            int argument;
            uint message = PointerFrame.Message(down, up, first, end, region, out argument);
            Validate();
            Check(target);
            if (first) entering(this);
            CheckOwnership();
            limit.Remaining(NativeDragSession.Uptime, timeout);
            if (!PostMessage(target.Handle, message, new IntPtr(argument), parameter))
                throw new DirectedNotSent("input_unavailable", "the window rejected the frame gesture (Win32 " +
                                          Marshal.GetLastWin32Error() + ")");
            pressed = !end;
            if (!first && !end) moved = true;
            closed = end;
        }

        internal void Execute(Dictionary<string, object> command, int timeout, Action<DirectedPair> entering,
                              DirectedDeadline limit)
        {
            PostedPoint = false;
            string op = Wire.Str(command, "op");
            bool first = op == "press", end = op == "up";
            if (pressed == first || !first && !end && !(op == "move" && held))
                throw new Failure("invalid_request", "invalid directed pair transition");
            Wire.Keys(command, held && !first ? "op,id,x,y" : "op,id");
            Validate();
            if (Menu != null || Document && !key) throw new Failure("invalid_request", "document text does not accept key commands");
            if (frameHit.HasValue)
            {
                FrameButton(command, first, end, timeout, entering, limit);
                return;
            }
            if (key)
            {
                if (Document && first) activation.Check();
                if (first && queued)
                {
                    // The receiver was bound before reserving the pair. A missing
                    // GUI queue sample says nothing about PostMessage support.
                    // Keep capture/cleanup queries strict where they own state.
                    Native.GUI gui;
                    if (TryQueue(out gui) && QueueRecipient.Conflicts(original.Handle, gui.Focus, gui.Caret, gui.MenuOwner))
                        throw new Failure("input_unavailable", "the key queue selected another receiver");
                }
                PrepareState(first, end, limit);
                Validate();
                if (first) entering(this);
                if (TakenOver) throw new InputTakenOver();
                timeout = limit.Remaining(NativeDragSession.Uptime, timeout);
                if (end) closed = true; // never retry an uncertain KEYUP
                pressed = !end;
                unacknowledged = first && !queued;
                Key(end, timeout);
                unacknowledged = false;
                return;
            }
            if (first && NeedsHandoff && handoff == null)
                throw new Failure("input_unavailable", "no handoff available for the original drag");
            if (first) RequireInitialHit(localEntry);
            PrepareState(first, end, limit);
            if (first && !wheel && Borrowed) state.AllowForegroundRelease(limit);
            Validate();
            if (first) RequireInitialHit(localEntry);
            if (wheel)
            {
                // Wheel LPARAM uses screen coordinates, with no borrowed
                // mouse button and no corresponding release message.
                var position = NativeClientPoint.Pack(start.X, start.Y);
                entering(this);
                Pointer(original, down, value << 16, position, start, timeout, limit, () => closed = true);
                return;
            }
            var point = first || !held ? start : Point(command);
            var recipient = first ? original : Resolve(point);
            var client = NativeClientPoint.Client(recipient.Handle, point);
            var packed = NativeClientPoint.Pack(client.X, client.Y);
            if (TakenOver) throw new InputTakenOver();
            if (first) entering(this);
            Pointer(recipient, first ? down : end ? up : 0x200, end ? 0 : value, packed, point, timeout, limit, () => {
                if (first) CheckPressQueue(localEntry);
                else
                {
                    CheckContinuation();
                    // A later MOVE may itself start the first capture.
                    if (!end && capture == null && NeedsHandoff)
                        captureToken = NativeDesktopEvents.WatchCapture(held, IntPtr.Zero, root.Handle, thread);
                }
                if (end) closed = pendingMouseUp = true; // UP can commit Click even on timeout
                pressed = !end;
                unacknowledged = !end;
            });
            pendingMouseUp = unacknowledged = false;
            if (held && !first && !end) moved = true;
            if (!end)
            {
                Native.GUI currentQueue;
                if (!TryQueue(out currentQueue)) return;
                var handle = currentQueue.Capture;
                RememberCapture(handle, limit.ObservationBudget(NativeDragSession.Uptime));
                Captured(handle);
            }
        }

        void SignalTakeover()
        {
            try
            {
                using (var signal = EventWaitHandle.OpenExisting(DirectedInputClient.SignalName(Id)))
                    signal.Set();
            }
            catch (WaitHandleCannotBeOpenedException) { /* The original driver has exited. */ }
            catch (UnauthorizedAccessException) { /* Local cleanup is still required. */ }
        }

        internal void Cancel(bool takeover)
        {
            bool exposed = held && takeover && captureExposed && !unacknowledged && !pendingMouseUp;
            if (held && takeover && !exposed) SignalTakeover();
            try
            {
                if (!closed && state != null) state.Release(exposed ? captureToken : null);
            }
            finally
            {
                if (exposed) SignalTakeover();
                try
                {
                    if (Menu != null) Menu.Cancel();
                    else Abort();
                }
                finally
                {
                    try
                    {
                        EndModifiers();
                        if (state != null)
                        {
                            if (CaptureUnknown) state.PreserveCapture();
                            state.Dispose();
                        }
                    }
                    finally
                    {
                        EndTransfer();
                        if (handoff != null) handoff.Dispose();
                    }
                }
            }
        }

        internal bool CaptureUnknown { get; private set; }

        // A foreground notification can precede the application's own
        // release. Don't queue WM_CANCELMODE behind a handler that may
        // release and reclaim the same HWND for a new interaction.
        bool PreserveCapture(ref Native.GUI gui, bool acknowledged)
        {
            if (capture == null || !TakenOver) return false;
            bool foreground = Native.GetForegroundWindow() == root.Handle;
            if (!foreground && !NativeDesktopEvents.PointerDownOn(root.Handle)) return false;
            bool ended = captureToken != null && captureToken.Ended;
            if (ended && !captureToken.Activated) return true;
            if (!held) return gui.Capture != capture.Handle || ended;
            if (acknowledged && foreground && (gui.Capture == IntPtr.Zero || gui.Capture == capture.Handle))
            {
                // The first GUI sample and the lifetime notification are
                // asynchronous. A just-ended A may still be in the sample.
                // Observe the queue after activation, but never let a later
                // capture revive the authorization to cancel the old one.
                bool retained = gui.Capture != IntPtr.Zero && !Replaced(gui.Capture);
                UIntPtr ignored;
                if (Native.SendMessageTimeoutRaw(original.Handle, 0, IntPtr.Zero, IntPtr.Zero,
                                                 1 | 2 | 32, 120, out ignored) == IntPtr.Zero)
                {
                    CaptureUnknown = true;
                    return true;
                }
                root.Validate();
                // Captured() checks the actual cancellation receiver. Avoid
                // validating the same HWND twice before the next mouse move.
                if (original.Handle != root.Handle && original.Handle != capture.Handle) Check(original);
                gui = Queue();
                if (gui.Capture == IntPtr.Zero) return true;
                if (retained && gui.Capture == capture.Handle && !Replaced(gui.Capture)) return false;
                CaptureUnknown = true;
                return true;
            }
            if (gui.Capture == capture.Handle && !ended) return false;
            // Activation may cause a MOVE on the previous capture. A
            // transfer to B and a new claim by B look the same externally.
            CaptureUnknown = gui.Capture != IntPtr.Zero;
            return true;
        }

        // After the cancellation callback the application can hold a new
        // capture, even on the same HWND. A changed owner is not evidence
        // that cleanup succeeded. Never send a second cancel to that owner.
        void CheckCancellation(Window receiver)
        {
            if (receiver == null && !held) return;
            IntPtr remaining = Queue().Capture;
            if (remaining == IntPtr.Zero) return;
            if (receiver == null || remaining != receiver.Handle || TakenOver || Replaced(remaining))
            {
                if (held) CaptureUnknown = true;
                else if (receiver != null && remaining == receiver.Handle)
                    throw new Failure("execution_unknown", "cannot confirm cancellation of the original capture");
                return;
            }
            // A custom control can ignore WM_CANCELMODE. Only balance the
            // original retained capture in the verified inactive queue.
            Check(receiver);
            DirectedQueueState.Recover(receiver, thread, 0, 0);
            remaining = Queue().Capture;
            if (remaining == receiver.Handle)
                throw new Failure("execution_unknown", "target retained capture after WM_CANCELMODE");
            if (remaining != IntPtr.Zero && held) CaptureUnknown = true;
        }

        bool NestedOwner(IntPtr window)
        {
            uint pid;
            uint owner = Native.GetWindowThreadProcessId(window, out pid);
            Native.GUI live;
            return transfer != null && pid == original.Pid && owner == thread &&
                !Native.IsWindowVisible(window) && !Native.Inside(root.Handle, window) &&
                Native.GetForegroundWindow() != root.Handle && !TakenOver &&
                TryQueue(out live) && live.Capture == window && live.MenuOwner == IntPtr.Zero &&
                live.MoveSize == IntPtr.Zero && transfer.Owns(window, owner, Native.Generation(window));
        }

        // OLE-style drag loops can take capture on a nonvisual window of
        // the source thread, then wait inside MOVE. A normal UP could drop
        // on the user's desktop. Cancel only this proven, still-live transfer.
        void CancelNested(IntPtr window)
        {
            CaptureUnknown = true;
            if (transfer == null || !held || !unacknowledged || capture == null) return;
            NativeDesktopEvents.DrainCapture(20);
            if (!NestedOwner(window)) return;
            NativeInputAccess.RequireWindow(window);
            if (!NestedOwner(window)) return;
            NestedCancellation = "notInvoked";
            if (!PostMessage(window, 0x100, new IntPtr(27), new IntPtr(0x00010001))) return;
            NestedCancellation = "possible";
            uint pid;
            if (Native.GetWindowThreadProcessId(window, out pid) != thread || pid != original.Pid ||
                !Native.IsWindow(window) ||
                !PostMessage(window, 0x101, new IntPtr(27), new IntPtr(unchecked((int)0xc0010001)))) return;
            NestedCancellation = "invoked";
            double until = NativeDragSession.Uptime + 280;
            do
            {
                Native.GUI live;
                if (!TryQueue(out live)) return;
                if (live.Capture != window)
                {
                    CaptureUnknown = live.Capture != IntPtr.Zero;
                    return;
                }
                if (!NestedOwner(window)) return;
                Thread.Sleep(4);
            } while (NativeDragSession.Uptime < until);
        }

        // Our queue released A. Let WM_ACTIVATE finish before cancelling
        // A's private drag state. A newly acquired capture (including A)
        // belongs to the application. Never follow it with WM_CANCELMODE.
        void CancelReleasedCapture()
        {
            if (!Responsive(original, 200))
            {
                CaptureUnknown = true;
                return;
            }
            Check(capture);
            var live = Queue();
            if (live.Capture != IntPtr.Zero || live.MenuOwner != IntPtr.Zero || live.MoveSize != IntPtr.Zero ||
                NativeDesktopEvents.PointerDownOn(root.Handle))
            {
                CaptureUnknown = true;
                return;
            }
            Emit(capture, 0x001f, 0, IntPtr.Zero, 500);
            CheckCancellation(capture);
        }

        void Abort()
        {
            // UP is terminal even when the sender times out. In that case
            // the only remaining obligation is a proven, surviving capture.
            bool captureOnly = pendingMouseUp;
            pendingMouseUp = false;
            if (!captureOnly && (closed || !pressed)) return;
            closed = true;
            try
            {
                root.Validate();
                Check(original);
                if (unacknowledged || captureOnly)
                {
                    // A timeout does not stop a running window procedure. It
                    // may take, transfer or release capture after the driver dies.
                    // Give that queue a bounded chance to finish. Do not
                    // resend the original action or address a stale child.
                    UIntPtr ignored;
                    Native.SendMessageTimeoutRaw(original.Handle, 0, IntPtr.Zero, IntPtr.Zero, 1 | 2 | 32, 1500, out ignored);
                    root.Validate();
                    Check(original);
                }
                if (key)
                {
                    // A paired release stays with DOWN even if Tab moved focus.
                    if (!(Native.GetForegroundWindow() == root.Handle && Native.GetAsyncKeyState(value) < 0))
                        Key(true, 200);
                    return;
                }
                if (!captureOnly && UnconfirmedHandoff) CaptureUnknown = true;
                if (CaptureUnknown) return;
                var gui = Queue();
                if (held && gui.Capture != IntPtr.Zero && !Native.Inside(root.Handle, gui.Capture))
                {
                    // Do not let a live foreign capture look like a destroyed
                    // original child in the NativeWindowEnded handler below.
                    CancelNested(gui.Capture);
                    return;
                }
                if (unacknowledged && captureToken != null && TakenOver)
                {
                    NativeDesktopEvents.DrainCapture(20);
                    gui = Queue();
                    if (captureToken.ReplacedBy(gui.Capture))
                    {
                        CaptureUnknown = true;
                        return;
                    }
                }
                if (state != null && state.ReleasedCapture && capture != null)
                {
                    CancelReleasedCapture();
                    return;
                }
                if (PreserveCapture(ref gui, !captureOnly && !unacknowledged)) return;
                if (!unacknowledged && Replaced(gui.Capture))
                {
                    CaptureUnknown = true;
                    return;
                }
                // A real press can arrive while our held gesture still
                // owns the same local capture. Letting that release reach
                // the abandoned button can invoke it. Cancel only the exact
                // capture we established and then observed after DOWN.
                if (NativeDesktopEvents.PointerDownOn(root.Handle) &&
                    !(held && !captureOnly && state != null && state.Captured && capture == original &&
                      gui.Capture == original.Handle && gui.MenuOwner == IntPtr.Zero && gui.MoveSize == IntPtr.Zero))
                    return;
                if (captureOnly && (TakenOver || capture == null || gui.Capture != capture.Handle ||
                    gui.MenuOwner != IntPtr.Zero || gui.MoveSize != IntPtr.Zero)) return;
                var receiver = Captured(gui.Capture);
                if (held && receiver != null && !captureOnly && !unacknowledged)
                {
                    // Checking the receiver itself can take time. Do not
                    // follow a transfer observed after the last command.
                    var last = Queue().Capture;
                    if (last != receiver.Handle || Replaced(last))
                    {
                        CaptureUnknown = last != IntPtr.Zero;
                        return;
                    }
                }
                if (receiver == null && (gui.MenuOwner != IntPtr.Zero || gui.MoveSize != IntPtr.Zero || TakenOver))
                    return;
                // DefWindowProc releases the application's own capture. Never
                // synthesize an UP that could activate an abandoned command.
                Emit(receiver ?? original, 0x001f, 0, IntPtr.Zero, 500);
                CheckCancellation(receiver);
            }
            catch (NativeWindowEnded) { /* No live original recipient. */ }
        }
    }
}
