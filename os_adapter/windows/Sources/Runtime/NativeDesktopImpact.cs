// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;

namespace ComputerUse.Windows
{
    // One passive event source on the parent message pump survives a read-worker
    // replacement. It never records keystrokes, clipboard data or window titles.
    internal sealed class NativeDesktopEvents : IDisposable
    {
        static long focuses;
        static readonly ForegroundHistory history = new ForegroundHistory(Native.GetForegroundWindow);
        // Only the directed owner waits here. The passive event thread
        // never calls the target or changes the queue itself.
        internal static readonly AutoResetEvent DirectedWake = new AutoResetEvent(false);
        internal static readonly AutoResetEvent FrontCaptureEnd = new AutoResetEvent(false);
        internal static readonly AutoResetEvent CaptureStart = new AutoResetEvent(false);
        internal static volatile bool TrackingButton;
        internal static volatile DragCaptureTransfer PendingMove;
        static readonly Native.EventProc changed = (hook, kind, h, obj, child, tid, time) => {
            var transfer = PendingMove;
            if (transfer != null && (kind == 8 || kind == 9))
                transfer.Changed(kind, h, tid, Native.Generation(h));
            // During the first DOWN the actual capturing child need not
            // be the window which received the button message.
            if (kind == 8) // EVENT_SYSTEM_CAPTURESTART
            {
                CaptureStart.Set();
                CaptureStarted(gestureCapture, h);
                CaptureStarted(operationCapture, h);
                return;
            }
            if (kind == 9) // EVENT_SYSTEM_CAPTUREEND
            {
                CaptureEnded(gestureCapture, h);
                CaptureEnded(operationCapture, h);
                if (TrackingButton && h != IntPtr.Zero && Native.GetAncestor(h, 2) == Native.GetForegroundWindow())
                    FrontCaptureEnd.Set();
                return;
            }
            if (kind == 3)
            {
                // A background thread can announce its own active HWND after a
                // local mouse message. Count the desktop owner, not that hint.
                long stamp;
                var foreground = Foreground(out stamp);
                if (h == foreground)
                {
                    Activated(gestureCapture, h);
                    Activated(operationCapture, h);
                }
                if (captureHook != IntPtr.Zero) DirectedWake.Set();
            }
            else if (h != IntPtr.Zero && Native.GetAncestor(h, 2) == Native.GetForegroundWindow())
            {
                Interlocked.Increment(ref focuses);
                // FOREGROUND can precede the new active queue. Wake the
                // existing owner again to sample its own capture, without
                // treating the focus notification as evidence of takeover.
                var token = gestureCapture;
                if (token != null && !token.Ended && token.Root == Native.GetForegroundWindow()) DirectedWake.Set();
            }
        };
        // A click on a second application must not replace the held drag's
        // capture history. Both the owner and its recovery copy need to see
        // an END followed by a new interaction on precisely the same HWND.
        static volatile CaptureToken gestureCapture, operationCapture;
        static void CaptureStarted(CaptureToken token, IntPtr h)
        {
            if (token == null || token.Thread == 0 || token.Window != IntPtr.Zero ||
                token.Activated || token.Ended || h == IntPtr.Zero) return;
            uint pid;
            if (Native.GetWindowThreadProcessId(h, out pid) == token.Thread && Native.GetAncestor(h, 2) == token.Root)
            {
                token.Generation = Native.Generation(h);
                token.Window = h;
            }
        }
        static void CaptureEnded(CaptureToken token, IntPtr h)
        {
            if (token != null && token.Window == h) token.Ended = true;
        }
        static void Activated(CaptureToken token, IntPtr h)
        {
            if (token != null && !token.Ended && h == token.Root) token.Activated = true;
        }
        internal sealed class CaptureToken
        {
            internal volatile IntPtr Window;
            internal IntPtr Root;
            internal uint Thread;
            internal long Generation;
            internal volatile bool Ended, Activated;
            internal bool ReplacedBy(IntPtr current)
            {
                return current != IntPtr.Zero && (current != Window || Ended || Native.Generation(current) != Generation);
            }
        }
        static System.Windows.Forms.WindowsFormsSynchronizationContext captureEvents;
        static IntPtr foregroundHook, focusHook, captureHook;
        internal static void DrainCapture(double remaining)
        {
            var pump = captureEvents;
            if (pump != null && remaining >= 1)
            {
                // ReleaseCapture followed by SetCapture inside MOVE can leave
                // the old CAPTUREEND queued for this very same HWND. Let our
                // own observer process pending events before publishing the
                // next token. Millisecond timestamps cannot separate them.
                // A late callback may only signal its own completed step.
                var turn = new System.Threading.Tasks.TaskCompletionSource<bool>();
                try
                {
                    pump.Post(_ => turn.TrySetResult(true), null);
                    turn.Task.Wait((int)Math.Min(20, remaining));
                }
                catch (InvalidOperationException) { /* Pump shutting down. Keep the delivered event recorded. */ }
            }
        }
        internal static CaptureToken WatchCapture(bool held, IntPtr window, IntPtr root, uint thread = 0)
        {
            var token = new CaptureToken { Window = window, Root = root, Thread = thread,
                                           Generation = window == IntPtr.Zero ? 0 : Native.Generation(window),
                                           Activated = foregroundHook == IntPtr.Zero || Native.GetForegroundWindow() == root };
            if (held) gestureCapture = token;
            else operationCapture = token;
            return token;
        }

        internal static IntPtr Foreground(out long stamp)
        {
            IntPtr foreground = history.Sample(out stamp);
            if (foregroundHook == IntPtr.Zero) stamp = -1;
            return foreground;
        }
        internal static long Focuses { get { return focusHook == IntPtr.Zero ? -1 : Interlocked.Read(ref focuses); } }

        internal static bool PointerDownOn(IntPtr root)
        {
            if (root == IntPtr.Zero || (Native.GetAsyncKeyState(1) >= 0 &&
                Native.GetAsyncKeyState(2) >= 0 && Native.GetAsyncKeyState(4) >= 0)) return false;
            Native.POINT p;
            return Native.GetCursorPos(out p) && Native.Inside(root, Native.WindowFromPoint(p));
        }

        internal static Func<bool> ObserveOwner(IntPtr target)
        {
            return history.Observe(target, () => NativeDesktopImpact.LastActivity, () => PointerDownOn(target));
        }

        // A background HWND with real capture can receive the user's first
        // button before Windows activates the window. By then the old drag
        // could consume the user's UP. Yield as the real pointer enters the
        // uncovered target during a held gesture. Movement over the covering
        // foreground window and a stationary pointer cause no interruption.
        internal static Func<bool> ObserveHeldOwner(IntPtr target)
        {
            var current = ObserveOwner(target);
            var entry = new PointerEntry();
            Native.POINT start;
            entry.Observe(false, Native.GetCursorPos(out start), start.X, start.Y);
            bool lost = false;
            return () => {
                if (lost) return false;
                Native.POINT p;
                lost = !current() || entry.Observe(false, Native.GetCursorPos(out p), p.X, p.Y) &&
                    Native.Inside(target, Native.WindowFromPoint(p));
                return !lost;
            };
        }

        internal static NativeDesktopEvents Observe(bool collectFocus = true, bool trackCapture = false)
        {
            foregroundHook = Native.SetWinEventHook(3, 3, IntPtr.Zero, changed, 0, 0, 0);
            if (collectFocus) focusHook = Native.SetWinEventHook(0x8005, 0x8005, IntPtr.Zero, changed, 0, 0, 0);
            if (trackCapture) captureHook = Native.SetWinEventHook(8, 9, IntPtr.Zero, changed, 0, 0, 0);
            if (captureHook != IntPtr.Zero) captureEvents = new System.Windows.Forms.WindowsFormsSynchronizationContext();
            return new NativeDesktopEvents();
        }

        public void Dispose()
        {
            if (foregroundHook != IntPtr.Zero) Native.UnhookWinEvent(foregroundHook);
            if (focusHook != IntPtr.Zero) Native.UnhookWinEvent(focusHook);
            if (captureHook != IntPtr.Zero) Native.UnhookWinEvent(captureHook);
            foregroundHook = focusHook = captureHook = IntPtr.Zero;
            gestureCapture = operationCapture = null;
            if (captureEvents != null) { captureEvents.Dispose(); captureEvents = null; }
        }
    }

    internal sealed class NativeDesktopImpact
    {
        [StructLayout(LayoutKind.Sequential)]
        struct LastInput { internal uint Size, Time; }

        [DllImport("user32.dll")] static extern bool GetClipCursor(out Native.RECT rect);

        [DllImport("user32.dll")]
        static extern bool GetLastInputInfo(ref LastInput input);

        internal static uint? LastActivity
        {
            get
            {
                var input = new LastInput { Size = (uint)Marshal.SizeOf(typeof(LastInput)) };
                return GetLastInputInfo(ref input) ? (uint?)input.Time : null;
            }
        }

        sealed class Sample
        {
            internal readonly double Time = Wire.Now;
            internal readonly long Activations, Focuses = NativeDesktopEvents.Focuses;
            internal readonly IntPtr Foreground;
            internal readonly IntPtr? Above;
            internal readonly long Generation, AboveGeneration;
            internal readonly long GlobalEvents = Interlocked.Read(ref Native.GlobalEvents);
            internal readonly uint Clipboard = Native.GetClipboardSequenceNumber();
            internal readonly uint? Activity;
            internal readonly Native.POINT? Cursor;
            internal readonly Native.RECT? Clip;
            internal readonly Native.GUI? Queue;

            internal Sample(IntPtr target, bool directed)
            {
                Foreground = NativeDesktopEvents.Foreground(out Activations);
                Generation = Native.Generation(Foreground);
                Above = NativeTargetLayer.Above(target, h => Native.GetWindow(h, 3), Native.IsWindow,
                                                Native.IsWindowVisible, DesktopDecorationWindow.IsDecoration,
                                                Native.MonitorFromWindow);
                if (Above.HasValue && Above != IntPtr.Zero) AboveGeneration = Native.Generation(Above.Value);
                Activity = LastActivity;
                var gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
                if (Native.GetGUIThreadInfo(0, ref gui) && Foreground != IntPtr.Zero && gui.Active == Foreground)
                    Queue = gui;
                Native.POINT point;
                if (Native.GetCursorPos(out point)) Cursor = point;
                Native.RECT clip;
                if (directed && GetClipCursor(out clip)) Clip = clip;
            }
        }

        readonly IntPtr target;
        readonly long generation;
        readonly Sample start;
        readonly string kind;
        readonly bool measureCapture;
        readonly bool evidence;
        Sample before;
        bool changed, foregroundMissing, focus, cursor, order, clipboard, activity, beforeInput, synchronousActivation;
        bool captureChanged, captureMissing, clipChanged, clipMissing, orderMissing;
        internal bool Executed { get; private set; }

        internal NativeDesktopImpact(IntPtr target, string kind, bool measureCapture, bool evidence)
        {
            this.evidence = evidence;
            this.target = target;
            this.kind = kind;
            this.measureCapture = measureCapture;
            generation = Native.Generation(target);
            start = new Sample(target, measureCapture);
        }

        bool Alive(IntPtr h, long birth)
        {
            return h != IntPtr.Zero && Native.GenerationTrackingAvailable && Native.Generation(h) == birth &&
                Native.IsWindow(h) && Native.IsWindowVisible(h) && Native.IsWindowEnabled(h) && !Native.IsIconic(h);
        }

        Sample Update()
        {
            var end = new Sample(target, measureCapture);
            bool observed = start.Foreground != IntPtr.Zero && end.Foreground != IntPtr.Zero;
            foregroundMissing |= !observed;
            changed |= observed && (start.Foreground != end.Foreground || start.Generation != end.Generation) ||
                start.Activations >= 0 && end.Activations > start.Activations;
            focus |= start.Focuses >= 0 && end.Focuses > start.Focuses ||
                start.Queue.HasValue && end.Queue.HasValue && start.Queue.Value.Focus != end.Queue.Value.Focus;
            if (measureCapture)
            {
                if (start.Queue.HasValue && end.Queue.HasValue)
                    captureChanged |= start.Queue.Value.Capture != end.Queue.Value.Capture;
                else captureMissing = true;
                // Confinement can change without moving the pointer. It is
                // shared, with no ownership token for a blind restoration.
                if (start.Clip.HasValue && end.Clip.HasValue)
                    clipChanged |= !start.Clip.Value.Equals(end.Clip.Value);
                else clipMissing = true;
            }
            cursor |= start.Cursor.HasValue && end.Cursor.HasValue && !start.Cursor.Value.Equals(end.Cursor.Value);
            if (!start.Above.HasValue || !end.Above.HasValue) orderMissing = true;
            else order |= start.Above != end.Above || start.AboveGeneration != end.AboveGeneration;
            clipboard |= start.Clipboard != end.Clipboard;
            activity |= start.Activity.HasValue && end.Activity.HasValue && start.Activity != end.Activity;
            return end;
        }

        internal void BeforeExecute()
        {
            before = Update();
            beforeInput = !changed && !focus && !cursor && !activity && start.Foreground != IntPtr.Zero;
        }

        static string Evidence(bool seen, bool observed)
        {
            return seen ? "yes" : observed ? "no" : "unknown";
        }

        object Observation(Sample sample, string stage)
        {
            string relation = sample.Foreground == IntPtr.Zero || target == IntPtr.Zero ? "unknown" :
                sample.Foreground == target ? "target" : "other";
            return Wire.Obj("source", "desktop", "stage", stage, "timeMs", sample.Time,
                            "foreground", relation, "activations", sample.Activations < 0 ? null : (object)sample.Activations,
                            "focusKnown", sample.Queue.HasValue, "activityKnown", sample.Activity.HasValue);
        }

        void Measure(Dictionary<string, object> impact, Sample end, bool finish = false)
        {
            if (evidence)
                impact["observations"] = finish || before == null
                    ? new[] { Observation(start, "start"), Observation(end, "finish") }
                    : new[] { Observation(start, "start"), Observation(before, "before"), Observation(end, "after") };
            bool known = !foregroundMissing && start.Activations >= 0 && end.Activations >= 0 &&
                start.Foreground != IntPtr.Zero && end.Foreground != IntPtr.Zero;
            impact["foregroundChanged"] = Evidence(changed || Equals(impact["foregroundChanged"], "yes"), known);
            impact["foregroundRestoration"] = changed ? "retained" : known ? "notNeeded" : "unknown";
            var desktop = Wire.Obj(
                "globalInput", Evidence(start.GlobalEvents != end.GlobalEvents, true),
                "keyboardFocus", Evidence(focus, start.Focuses >= 0 && end.Focuses >= 0 && start.Queue.HasValue && end.Queue.HasValue),
                "cursor", Evidence(cursor, start.Cursor.HasValue && end.Cursor.HasValue),
                "targetOrder", Evidence(order, !orderMissing && Native.IsWindow(target) && Native.Generation(target) == generation),
                "clipboard", Evidence(clipboard, start.Clipboard != 0 && end.Clipboard != 0),
                "inputActivity", Evidence(activity, start.Activity.HasValue && end.Activity.HasValue));
            if (measureCapture)
            {
                desktop["capture"] = Evidence(captureChanged, !captureMissing);
                desktop["cursorClip"] = Evidence(clipChanged, !clipMissing);
            }
            impact["desktopChanges"] = desktop;
        }

        static Dictionary<string, object> Empty(string coverage)
        {
            return Wire.Obj("coverage", coverage, "effects", new object[0], "foregroundChanged", "unknown",
                            "clipboardRestoration", "notUsed");
        }

        internal void Record(Dictionary<string, object> result)
        {
            Executed = true;
            object raw;
            var impact = result.TryGetValue("impact", out raw) && raw != null ? Wire.Object(raw) : Empty("partial");
            // A frame can cross its previous neighbour and be lowered again
            // between our two samples. The sender observed that change.
            var effects = ((System.Collections.IEnumerable)impact["effects"]).Cast<object>().Select(Wire.Object);
            order |= effects.Any(e => Equals(e["stage"], "preparation") && Equals(e["mechanism"], "SetWindowPos"));
            var end = Update();
            Measure(impact, end);
            result["impact"] = impact;
            if (kind == "launch" && !Equals(result["dispatch"], "notDispatched"))
            {
                // The startup summary is delivered on the first observation,
                // separately from the action journal's structured impact.
                string observed = Equals(impact["foregroundChanged"], "yes")
                    ? "A foreground switch was observed during startup."
                    : Equals(impact["foregroundChanged"], "no")
                    ? "No foreground switch was observed during startup."
                    : "Foreground changes during startup could not be determined.";
                result["detail"] += " The Shell request used SW_SHOWNOACTIVATE. " + observed;
            }
            // A foreground change concurrent with a read, menu opening, async
            // PostMessage or other user activity is not ours to reverse.
            synchronousActivation |= beforeInput && kind == "click" && start.Foreground != target &&
                end.Foreground == target && Equals(result["dispatch"], "dispatched") &&
                effects.Any(e =>
                    Equals(e["stage"], "input") && Equals(e["state"], "invoked") &&
                    Equals(e["mechanism"], "SendMessageTimeoutW"));
        }

        static bool Idle(Native.GUI? queue)
        {
            return queue.HasValue && queue.Value.MenuOwner == IntPtr.Zero &&
                queue.Value.Capture == IntPtr.Zero && queue.Value.MoveSize == IntPtr.Zero &&
                (queue.Value.Flags & 0x1e) == 0;
        }

        bool OwnsActivation(Sample end)
        {
            return synchronousActivation && start.Activations >= 0 && end.Activations == start.Activations + 1 &&
                !activity && !cursor && start.Activity.HasValue && start.Activity == end.Activity &&
                start.Cursor.HasValue && end.Cursor.HasValue && Idle(start.Queue) && Idle(end.Queue) &&
                end.Foreground == target && Alive(start.Foreground, start.Generation) && Alive(target, generation) &&
                Native.GetForegroundWindow() == target;
        }

        internal Dictionary<string, object> Finish(Request request)
        {
            var impact = Empty("complete");
            var end = Update();
            Measure(impact, end, true);
            if (OwnsActivation(end) && !request.Token.IsCancellationRequested && Wire.Now < request.Deadline &&
                OwnsActivation(Update()))
            {
                bool accepted = Native.SetForegroundWindow(start.Foreground);
                impact["effects"] = new[] { Wire.Obj("stage", "cleanup", "device", "focus", "transport", "activation",
                                                     "mechanism", "SetForegroundWindow", "state", "invoked") };
                // Across queues the activation completes asynchronously. Observe
                // this request only, never send a second activation or wait past
                // a new owner's transition.
                double until = Math.Min(request.Deadline, Wire.Now + 100);
                end = Update();
                while (accepted && (end.Foreground == target || end.Foreground == IntPtr.Zero) &&
                       !activity && !cursor && !request.Token.IsCancellationRequested && Wire.Now + 2 < until)
                {
                    Thread.Sleep(2);
                    end = Update();
                }
                Measure(impact, end, true);
                bool returned = end.Foreground == start.Foreground && end.Generation == start.Generation;
                impact["foregroundRestoration"] = returned ? "restored" :
                    activity || cursor || (end.Foreground != target && end.Foreground != IntPtr.Zero)
                    ? "ownershipLost" : "failed";
            }
            else if (synchronousActivation && changed && (activity || cursor || end.Foreground != target))
                impact["foregroundRestoration"] = "ownershipLost";
            return Wire.Obj("impact", impact, "preparation", new string[0], "cleanup", "complete");
        }
    }
}
