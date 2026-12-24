// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;
using System.Threading;

namespace ComputerUse.Windows
{
    // Expose a synchronous button/key to GetKeyState and GetKeyboardState in
    // the inactive queue. Do not join the sender to the recipient: same-queue
    // SendMessageTimeout has no useful timeout. This thread owns no windows.
    internal sealed class DirectedQueueState : IDisposable
    {
        [StructLayout(LayoutKind.Sequential)]
        struct Message
        {
            internal IntPtr Window;
            internal uint Id;
            internal UIntPtr WParam;
            internal IntPtr LParam;
            internal uint Time;
            internal Native.POINT Point;
            internal uint Private;
        }
        [DllImport("user32.dll", EntryPoint = "PeekMessageW")]
        static extern bool PeekMessage(out Message message, IntPtr h, uint min, uint max, uint remove);
        [DllImport("user32.dll")] static extern bool AttachThreadInput(uint sender, uint receiver, bool attach);
        [DllImport("user32.dll")] static extern short GetKeyState(int code);
        [DllImport("user32.dll")] static extern int GetSystemMetrics(int index);
        [DllImport("user32.dll")] static extern bool GetKeyboardState([Out] byte[] state);
        [DllImport("user32.dll")] static extern bool SetKeyboardState(byte[] state);

        [DllImport("user32.dll")] static extern IntPtr GetCapture();
        [DllImport("user32.dll")] static extern IntPtr SetCapture(IntPtr window);
        [DllImport("user32.dll")] static extern bool ReleaseCapture();

        readonly uint thread;
        readonly int key, modifiers;
        readonly Window target;
        readonly double deadline;
        readonly bool recovery, button, foregroundAccelerator;
        AutoResetEvent nextButton;
        ManualResetEventSlim foregroundEnded;
        Exception buttonError;
        readonly ManualResetEventSlim ready = new ManualResetEventSlim();
        readonly ManualResetEventSlim release = new ManualResetEventSlim();
        readonly ManualResetEventSlim restored = new ManualResetEventSlim();
        readonly ManualResetEventSlim finish = new ManualResetEventSlim();
        NativeDesktopEvents.CaptureToken relinquish;
        internal bool ReleasedCapture { get; private set; }
        readonly Thread worker;
        readonly ManualResetEventSlim entered, proceed;
        bool captured;
        Action capturing;
        readonly bool standby;
        bool balanceBorrowed, balanceChecked;
        internal bool EndStandby(bool balance)
        {
            balanceBorrowed = balance;
            Dispose();
            // Joining an expired thread is not an acknowledgement that
            // the worker received and checked this recovery request.
            return balanceChecked;
        }
        volatile bool preserveCapture;
        internal void PreserveCapture() { preserveCapture = true; }
        internal NativeDesktopEvents.CaptureToken CaptureToken;
        Exception error;
        internal bool Applied { get; private set; }
        internal bool Captured { get { return captured; } }

        DirectedQueueState(Window target, uint thread, int key, int modifiers, double deadline,
                           bool recovery = false, bool enter = false,
                           bool button = false, bool standby = false, bool foregroundAccelerator = false)
        {
            this.target = target;
            this.recovery = recovery;
            this.button = button;
            this.standby = standby;
            this.foregroundAccelerator = foregroundAccelerator;
            this.thread = thread;
            this.key = key;
            this.modifiers = modifiers;
            this.deadline = deadline;
            if (enter)
            {
                entered = new ManualResetEventSlim();
                proceed = new ManualResetEventSlim();
            }
            worker = new Thread(Run) { IsBackground = true, Name = "Directed input queue state" };
        }

        bool Inactive(bool allowCapture = false)
        {
            uint pid;
            var foreground = Native.GetForegroundWindow();
            if (foreground == IntPtr.Zero || Native.GetWindowThreadProcessId(foreground, out pid) == thread ||
                Native.GetWindowThreadProcessId(target.Handle, out pid) != thread || pid != target.Pid)
                return false;
            var info = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            return Native.GetGUIThreadInfo(thread, ref info) && info.Active != foreground &&
                info.MenuOwner == IntPtr.Zero && info.MoveSize == IntPtr.Zero &&
                (info.Capture == IntPtr.Zero || recovery || allowCapture);
        }

        // A held physical button belongs to the foreground editor only
        // when that separate queue actually owns capture. A key-down bit
        // by itself cannot tell us which application the user is dragging.
        static bool ForegroundCapture(uint targetThread)
        {
            uint pid;
            var foreground = Native.GetForegroundWindow();
            var info = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            return foreground != IntPtr.Zero && Native.GetGUIThreadInfo(0, ref info) &&
                info.Active == foreground && info.Capture != IntPtr.Zero &&
                Native.GetWindowThreadProcessId(foreground, out pid) != targetThread &&
                Native.Inside(foreground, info.Capture);
        }

        // Messages and the synchronous key table use logical buttons.
        // GetAsyncKeyState always takes the physical button, even when the
        // user has swapped primary and secondary since the last gesture.
        internal static bool PhysicalKeyDown(int code)
        {
            const int SM_SWAPBUTTON = 23;
            if ((code == 1 || code == 2) && GetSystemMetrics(SM_SWAPBUTTON) != 0)
                code = code == 1 ? 2 : 1;
            return Native.GetAsyncKeyState(code) < 0;
        }

        // During a new foreground press the physical bit can become
        // visible just before the editor handles DOWN and takes capture.
        // A notification only wakes us. Re-read ownership either way.
        internal static bool WaitForButtonOwner(uint targetThread, int code)
        {
            if (!PhysicalKeyDown(code) || ForegroundCapture(targetThread)) return true;
            var foreground = Native.GetForegroundWindow();
            uint pid;
            if (foreground == IntPtr.Zero || Native.GetWindowThreadProcessId(foreground, out pid) == targetThread)
                return false;
            NativeDesktopEvents.CaptureStart.Reset();
            if (PhysicalKeyDown(code) && !ForegroundCapture(targetThread))
                NativeDesktopEvents.CaptureStart.WaitOne(12);
            return Native.GetForegroundWindow() == foreground &&
                (!PhysicalKeyDown(code) || ForegroundCapture(targetThread));
        }

        bool PrepareButton()
        {
            if (!button || !PhysicalKeyDown(key)) return true;
            if (!WaitForButtonOwner(thread, key)) return false;
            if (!PhysicalKeyDown(key)) return true;
            // Attachment can copy a foreground press. It can also arrive
            // during the entry MOVE. Clear that synchronous copy only in
            // the inactive queue, with our original capture if established.
            return ForegroundCapture(thread) && Inactive(allowCapture: captured) &&
                (!captured || GetCapture() == target.Handle) && Change(false);
        }

        bool CanAssociate()
        {
            return Inactive() && (button ? WaitForButtonOwner(thread, key) : !PhysicalConflict(key));
        }

        bool PhysicalConflict(int code)
        {
            // Mouse buttons require an independent capture owner. A key
            // held on another input queue can coexist with our own key pair.
            return (code == 1 || code == 2 || code == 4) &&
                PhysicalKeyDown(code) && !ForegroundCapture(thread);
        }

        bool ForegroundAcceleratorReady()
        {
            uint pid;
            var foreground = Native.GetForegroundWindow();
            if (foreground == IntPtr.Zero || Native.GetWindowThreadProcessId(foreground, out pid) != thread ||
                Native.GetWindowThreadProcessId(target.Handle, out pid) != thread || pid != target.Pid)
                return false;
            var info = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            return Native.GetGUIThreadInfo(thread, ref info) && info.MenuOwner == IntPtr.Zero &&
                info.MoveSize == IntPtr.Zero;
        }

        // A foreground accelerator is read from the receiver key table.
        // Borrow that table only while the addressed window is already
        // foreground, then restore the saved snapshot before detaching.
        internal static DirectedQueueState StartForegroundAccelerator(Window target, uint thread, int key, int modifiers,
                                                                      double deadline)
        {
            var lease = new DirectedQueueState(target, thread, key, modifiers, deadline, foregroundAccelerator: true);
            if (modifiers == 0 || !lease.ForegroundAcceleratorReady()) return null;
            lease.worker.Start();
            try
            {
                lease.Activate();
                if (!lease.Applied)
                {
                    lease.Dispose();
                    return null;
                }
                return lease;
            }
            catch { lease.Dispose(); throw; }
        }

        internal static DirectedQueueState Start(Window target, uint thread, int key, int modifiers, double deadline,
                                                 Action approach = null,
                                                 bool button = false, bool standby = false, Action capturing = null)
        {
            var lease = new DirectedQueueState(target, thread, key, modifiers, deadline,
                                               enter: approach != null, button: button, standby: standby);
            if (!lease.CanAssociate()) return null;
            lease.capturing = capturing;
            if (button && !standby)
            {
                lease.nextButton = new AutoResetEvent(false);
                lease.foregroundEnded = new ManualResetEventSlim();
            }
            lease.worker.Start();
            try
            {
                if (approach != null)
                {
                    if (!lease.entered.Wait(300) || !lease.captured)
                        throw lease.error ?? new Failure("input_unavailable", "local mouse capture was not established");
                    // Use the independent sender. Only borrow the button
                    // after the recipient has handled this approach.
                    approach();
                }
                else lease.Activate();
                return lease;
            }
            catch { lease.Dispose(); throw; }
        }

        internal void Activate()
        {
            if (proceed != null) proceed.Set();
            if (!ready.Wait(300)) throw new Failure("input_unavailable", "queue association timed out");
            if (error != null) throw error;
        }

        // Recover only a bit borrowed by a dead sender, or the exact mouse
        // capture that survived an acknowledged WM_CANCELMODE.
        internal static void Recover(Window target, uint thread, int key, int modifiers)
        {
            var lease = new DirectedQueueState(target, thread, key, modifiers, 0, true);
            if (!lease.Inactive() || lease.PhysicalConflict(key)) return;
            lease.worker.Start();
            try
            {
                if (!lease.ready.Wait(350))
                    throw new Failure("execution_unknown", "directed state recovery was not confirmed");
            }
            finally { lease.Dispose(); }
        }

        void RunForegroundAccelerator()
        {
            bool attached = false, ownsBit = false;
            uint me = Native.GetCurrentThreadId();
            byte[] saved = null;
            try
            {
                Message ignored;
                PeekMessage(out ignored, IntPtr.Zero, 0, 0, 0);
                DirectedQueueTransition.BeforeChange();
                target.Validate();
                if (release.IsSet || !ForegroundAcceleratorReady() || !AttachThreadInput(me, thread, true)) return;
                attached = true;
                target.Validate();
                if (release.IsSet || !ForegroundAcceleratorReady()) return;
                saved = new byte[256];
                if (!GetKeyboardState(saved)) return;
                var state = (byte[])saved.Clone();
                QueueModifiers.Project(state, modifiers);
                if (key != 0) state[key] |= 128;
                if (!SetKeyboardState(state)) return;
                ownsBit = Applied = true;
                ready.Set();
                release.Wait((int)Math.Max(1, deadline - NativeDragSession.Uptime));
            }
            catch (Exception e) { error = e; }
            finally
            {
                try
                {
                    if (ownsBit)
                    {
                        if (!RestoreAccelerator(saved))
                            throw new Failure("execution_unknown", "foreground accelerator state release was not confirmed");
                    }
                }
                catch (Exception e) { error = e; }
                finally
                {
                    if (attached)
                    {
                        DirectedQueueTransition.BeforeChange();
                        if (!AttachThreadInput(me, thread, false) && Native.IsWindow(target.Handle))
                            error = new Failure("execution_unknown", "directed queue detach was not confirmed");
                    }
                    restored.Set();
                    ready.Set();
                }
            }
        }

        bool RestoreAccelerator(byte[] saved)
        {
            if (saved == null) return false;
            var state = (byte[])saved.Clone();
            // A modifier the user is still holding belongs to the user.
            if (PhysicalKeyDown(16)) { state[16] |= 128; state[0xa0] |= 128; }
            if (PhysicalKeyDown(17)) { state[17] |= 128; state[0xa2] |= 128; }
            if (PhysicalKeyDown(18)) { state[18] |= 128; state[0xa4] |= 128; }
            return SetKeyboardState(state);
        }

        void Run()
        {
            if (foregroundAccelerator)
            {
                RunForegroundAccelerator();
                return;
            }
            bool attached = false, ownsBit = false;
            uint me = Native.GetCurrentThreadId();
            try
            {
                Message ignored;
                PeekMessage(out ignored, IntPtr.Zero, 0, 0, 0);
                DirectedQueueTransition.BeforeChange();
                target.Validate();
                if (release.IsSet || !Inactive() || !AttachThreadInput(me, thread, true)) return;
                attached = true;
                target.Validate();
                if (release.IsSet || !CanAssociate()) return;
                if (standby)
                {
                    ready.Set();
                    if (!release.Wait((int)Math.Max(1, deadline + 1800 - NativeDragSession.Uptime)) || !balanceBorrowed)
                        return;
                    // Never attach to an already active user queue after a
                    // crash. This queue was joined while it was inactive.
                    if (GetKeyState(key) < 0 && !PhysicalKeyDown(key))
                    {
                        target.Validate();
                        if (!Change(false, primaryOnly: true))
                            throw new Failure("execution_unknown", "borrowed button recovery was not confirmed");
                    }
                    balanceChecked = true;
                    return;
                }
                // No key table survives a transition. Never overwrite a
                // later lock or modifier change.
                if (recovery)
                {
                    if (key == 0)
                    {
                        if (GetCapture() == target.Handle &&
                            !NativeDesktopEvents.PointerDownOn(Native.GetAncestor(target.Handle, 2)))
                            ReleaseCapture();
                    }
                    else if (!Change(false))
                        throw new Failure("execution_unknown", "abandoned queue bit could not be released");
                    return;
                }
                if (entered != null)
                {
                    if (!PrepareButton()) return;
                    // The entry MOVE precedes DOWN. Keep it free of the
                    // foreground chord even when no button is borrowed yet.
                    NeutralPointer();
                    // Some Windows versions can restrict capture to a single
                    // thread even on linked queues. An API return value alone
                    // is not evidence. Check here AND on the target thread.
                    if (GetCapture() != IntPtr.Zero) return;
                    if (capturing != null) capturing();
                    SetCapture(target.Handle);
                    captured = GetCapture() == target.Handle;
                    if (!captured) return;
                    entered.Set();
                    if (!proceed.Wait(850) || release.IsSet || GetCapture() != target.Handle) return;
                    target.Validate();
                }
                if (release.IsSet) return;
                if (key != 0)
                {
                    if (!PrepareButton() || !Change(true)) return;
                    ownsBit = Applied = true;
                }
                else NeutralPointer();
                if (button) NativeDesktopEvents.TrackingButton = true;
                try
                {
                    ready.Set();
                    if (button) MaintainButton();
                    else release.Wait((int)Math.Max(1, deadline - NativeDragSession.Uptime));
                }
                finally { if (button) NativeDesktopEvents.TrackingButton = false; }
            }
            catch (Exception e) { error = e; }
            finally
            {
                try
                {
                    if (ownsBit)
                    {
                        try
                        {
                            ReleaseExposedCapture();
                            if (!Change(false, primaryOnly: true))
                                throw new Failure("execution_unknown", "directed queue state release was not confirmed");
                            restored.Set();
                            finish.Wait(750);
                        }
                        finally
                        {
                            if (modifiers != 0 && !Change(false, modifiersOnly: true))
                                throw new Failure("execution_unknown", "modifier cleanup was not confirmed");
                        }
                    }
                }
                catch (Exception e) { error = e; }
                finally
                {
                    if (captured && !preserveCapture && (CaptureToken == null || !CaptureToken.Ended && CaptureToken.Window == target.Handle) &&
                        GetCapture() == target.Handle &&
                        !NativeDesktopEvents.PointerDownOn(Native.GetAncestor(target.Handle, 2)) &&
                        !ReleaseCapture() && GetCapture() == target.Handle)
                        error = new Failure("execution_unknown", "local capture release was not confirmed");
                    if (attached)
                    {
                        DirectedQueueTransition.BeforeChange();
                        if (!AttachThreadInput(me, thread, false) && Native.IsWindow(target.Handle))
                            error = new Failure("execution_unknown", "directed queue detach was not confirmed");
                    }
                    restored.Set();
                    ready.Set();
                    if (entered != null) entered.Set();
                }
            }
        }

        internal static bool ForegroundModifiers
        {
            get { return PhysicalKeyDown(16) || PhysicalKeyDown(17) || PhysicalKeyDown(18) ||
                         PhysicalKeyDown(0x5b) || PhysicalKeyDown(0x5c); }
        }

        // An approach or a wheel has no corresponding button bit. It may
        // still see the foreground modifiers inherited on attachment.
        void NeutralPointer()
        {
            var state = new byte[256];
            if (GetKeyboardState(state) && QueueModifiers.Project(state, 0) &&
                !release.IsSet && Inactive(allowCapture: captured))
                SetKeyboardState(state);
        }

        bool Change(bool down, bool primaryOnly = false, bool modifiersOnly = false)
        {
            var state = new byte[256];
            if (!GetKeyboardState(state)) return false;
            uint pid;
            bool user = Native.GetWindowThreadProcessId(Native.GetForegroundWindow(), out pid) == thread;
            if (down)
            {
                if (user || PhysicalConflict(key) || !button && !Inactive()) return false;
                // A freshly attached inactive queue may inherit the same
                // physical key that this receiver is about to handle. Keep
                // its UP local. Never adopt an unexplained pre-existing bit.
                if ((state[key] & 128) != 0 && (button || !PhysicalKeyDown(key))) return false;
                // Attachment can copy a foreground chord even when the
                // message specifies an unmodified key or mouse button.
                QueueModifiers.Project(state, modifiers);
                state[key] |= 128;
            }
            else
            {
                if (!modifiersOnly && (!user || !PhysicalKeyDown(key))) state[key] &= 127;
                // UP belongs to the same chord. A standby owner or crash
                // recovery must only release previously borrowed bits.
                if (primaryOnly && !standby && !user && Inactive(allowCapture: true))
                    QueueModifiers.Project(state, modifiers);
                if (!primaryOnly)
                    QueueModifiers.Release(state, modifiers, user ? (Func<int, bool>)PhysicalKeyDown : null);
            }
            return SetKeyboardState(state);
        }

        // A physical release on the separate foreground queue can drop
        // the borrowed bit even when DOWN or MOVE carries its button mask.
        // Reconcile on the associated thread before each step. Never poll
        // while idle and never join the synchronous sender to this queue.
        void MaintainButton()
        {
            // A foreground release can also happen while the target is
            // still handling DOWN. Wake the associated thread for that
            // transition, without acknowledging any pending sender step.
            var signals = new WaitHandle[] { release.WaitHandle, nextButton, NativeDesktopEvents.FrontCaptureEnd };
            var keys = new byte[256];
            while (true)
            {
                int signal = WaitHandle.WaitAny(signals, (int)Math.Max(1, deadline - NativeDragSession.Uptime));
                if (signal == 0 || signal == WaitHandle.WaitTimeout || release.IsSet || NativeDragSession.Uptime >= deadline) return;
                bool requested = signal == 1;
                try
                {
                    // GetKeyboardState alone can still show the previous
                    // high bit until the first individual GetKeyState call.
                    bool pressed = GetKeyState(key) < 0;
                    if (!GetKeyboardState(keys))
                        throw new DirectedNotSent("input_unavailable", "directed button state could not be read");
                    if (QueueModifiers.Project(keys, 0) || !pressed || (keys[key] & 128) == 0)
                    {
                        target.Validate();
                        if (!Inactive(allowCapture: true) || release.IsSet)
                            throw new DirectedNotSent("input_unavailable", "directed button queue no longer isolated");
                        keys[key] |= 128;
                        if (!SetKeyboardState(keys))
                            throw new DirectedNotSent("input_unavailable", "directed button state could not be restored");
                    }
                }
                catch (Exception e)
                {
                    // A notification may be late after a takeover. It
                    // cannot authorize dispatch. On the sender's request
                    // validate everything again and propagate any failure.
                    if (requested || !(e is Failure)) { buttonError = e; return; }
                }
                finally
                {
                    if (requested) ready.Set();
                    else foregroundEnded.Set();
                }
            }
        }

        // A release while the target is handling DOWN can invalidate a
        // read before we receive the capture notification. Give a short
        // overlapping foreground click a chance to finish first. A long
        // foreground drag must still allow independent background input.
        internal void AllowForegroundRelease(DirectedDeadline command)
        {
            if (!PhysicalKeyDown(key) || !ForegroundCapture(thread)) return;
            const int graceMs = 80;
            int wait = command.Remaining(NativeDragSession.Uptime, 4 * graceMs) / 4;
            if (wait > 0) foregroundEnded.Wait(wait);
        }

        internal void BeforeButtonEvent(DirectedDeadline command)
        {
            int remaining = command.Remaining(NativeDragSession.Uptime, 180);
            ready.Reset();
            nextButton.Set();
            if (!ready.Wait(remaining))
                throw new DirectedNotSent("input_unavailable", "directed button state was not confirmed before dispatch");
            if (buttonError != null) throw buttonError;
            if (restored.IsSet)
                throw new DirectedNotSent("input_unavailable", "directed button state has ended");
        }

        // Activation can enqueue a real mouse move on the still borrowed
        // capture, even with a stationary pointer. Retire that exact lifetime
        // on the already linked queue, before it can move into a new child.
        // Never join a foreground queue, or release a physical interaction.
        void ReleaseExposedCapture()
        {
            var token = relinquish;
            if (token == null || !button || token.Window == IntPtr.Zero || token.Ended ||
                Native.GetForegroundWindow() != token.Root || token.ReplacedBy(token.Window) ||
                PhysicalKeyDown(1) || PhysicalKeyDown(2) || PhysicalKeyDown(4) ||
                GetCapture() != token.Window || token.Ended) return;
            ReleasedCapture = ReleaseCapture() && GetCapture() == IntPtr.Zero;
        }

        internal void Release(NativeDesktopEvents.CaptureToken exposed = null)
        {
            relinquish = exposed;
            release.Set();
            if (proceed != null) proceed.Set();
            if (!restored.Wait(300)) throw new Failure("execution_unknown", "directed queue release timed out");
            if (error != null) throw error;
        }
        public void Dispose()
        {
            release.Set();
            finish.Set();
            if (proceed != null) proceed.Set();
            if (!worker.Join(500))
                throw new Failure("execution_unknown", "queue state owner did not finish");
            if (nextButton != null) nextButton.Dispose();
            if (foregroundEnded != null) foregroundEnded.Dispose();
            ready.Dispose();
            restored.Dispose();
            release.Dispose();
            finish.Dispose();
            if (entered != null) { entered.Dispose(); proceed.Dispose(); }
            if (error != null) throw error;
        }
    }
}
