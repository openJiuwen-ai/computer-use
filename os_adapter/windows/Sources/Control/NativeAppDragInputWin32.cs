// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // Root translations belong to the held session. The independent sender
    // resolves the target queue's actual capture at each addressed event.
    internal sealed class NativeAppDragInputWin32 : INativeDragInput, INativeAppDragContext, INativeAppDragReservation,
                                                   INativePointerEntry, INativePointerDelivery
    {
        readonly Window root, receiver;
        readonly Func<bool> sameOwner;
        readonly DirectedInputClient pair;
        readonly PointerDelivery delivery = new PointerDelivery();
        public PointerDelivery Delivery { get { return delivery; } }
        readonly NativePointerPoint origin;
        readonly NativeAppDragPosition position;
        System.Drawing.Rectangle frame;
        readonly NativeCaptureGeometry canvas = new NativeCaptureGeometry(0, 0, 1, 1, 1);

        internal NativeAppDragInputWin32(Dictionary<string, object> endpoint, Request request,
                                        Func<Dictionary<string, object>, Request, object> send)
        {
            request.Check();
            var handle = new IntPtr(Int64.Parse(Wire.Str(endpoint, "window")));
            root = new Window { Handle = handle, Pid = (uint)Wire.Num(endpoint, "pid", 1, UInt32.MaxValue, true),
                Started = Int64.Parse(Wire.Str(endpoint, "started")), Generation = Int64.Parse(Wire.Str(endpoint, "generation")) };
            root.Validate();
            sameOwner = NativeDesktopEvents.ObserveHeldOwner(handle);
            Frame(endpoint);
            NativeInputAccess.RequireWindow(handle);
            if (!Native.IsWindowVisible(handle) || Native.IsIconic(handle) || !Native.IsWindowEnabled(handle))
                throw new Failure("input_unavailable", "directed drag requires its visible, enabled original window");
            var screen = new Native.POINT { X = (int)Wire.Num(endpoint, "x", Int32.MinValue, Int32.MaxValue),
                                          Y = (int)Wire.Num(endpoint, "y", Int32.MinValue, Int32.MaxValue) };
            origin = new NativePointerPoint(screen.X, screen.Y);
            position = new NativeAppDragPosition(frame.X, frame.Y, origin);
            object raw;
            bool element = endpoint.TryGetValue("recipient", out raw);
            receiver = NativeClientPoint.Receiver(root, screen, request, skipDisabled: !element);
            pair = new DirectedInputClient(send, null, root, receiver);
            NativeClientPoint.RequirePressSource(receiver.Handle);
            if (element)
            {
                var expected = Wire.Object(raw);
                if (receiver.Handle.ToInt64().ToString() != Wire.Str(expected, "handle") ||
                    receiver.Pid != Convert.ToUInt32(expected["pid"]) ||
                    receiver.Started.ToString() != Wire.Str(expected, "started"))
                    throw new Failure("stale_target", "the original drag element changed receiving windows before DOWN");
            }
            RequireDesktop();
        }

        void Frame(Dictionary<string, object> endpoint)
        {
            var value = Wire.Object(endpoint["frame"]);
            frame = new System.Drawing.Rectangle((int)value["x"], (int)value["y"], (int)value["width"], (int)value["height"]);
            RequireFrame();
        }
        void RequireFrame()
        {
            if (Native.Bounds(root.Handle) != frame)
                throw new Failure("snapshot_expired", "directed window moved during this input step; no new point is selected");
        }
        public NativePointerPoint Resume(Dictionary<string, object> endpoint, Request request)
        {
            request.Check(); RequireDesktop(); Frame(endpoint);
            return position.Resume(frame.X, frame.Y);
        }

        public string EntryEffect { get { return pair.EntryEffect; } }
        public string HandoffEffect { get { return pair.HandoffEffect; } }
        public bool TakenOver { get { return pair.TakenOver || !sameOwner(); } }
        public bool CancelPair() { return pair.Cancel(null); }
        public void Reserve(Request request, int duration)
        {
            RequireFrame();
            pair.Mouse(0x201, origin, request, delivery, duration);
        }

        public IDisposable Acquire(Request request) { return new NativeDesktopLease(request); }
        public void RequireIdle(Request request) { request.Check(); RequireDesktop(); }
        public void RequireDesktop()
        {
            if (!Native.GenerationTrackingAvailable)
                throw new Failure("input_unavailable", "original directed recipient lifetime tracking is unavailable");
            try
            {
                root.Validate(); receiver.Validate();
                if (!Native.Inside(root.Handle, receiver.Handle)) throw new NativeDragRecipientGone();
            }
            catch (NativeWindowEnded) { throw new NativeDragRecipientGone(); }
            string reason;
            if (!Native.Interactive(out reason, requireForeground: false))
                throw Failure.DesktopUnavailable("Original directed input desktop unavailable: " + reason);
            NativeDesktopState.RequireInput();
            NativeInputAccess.RequireWindow(receiver.Handle);
        }
        public NativeCaptureGeometry Screen(NativePointerPoint[] points, Request request)
        { request.Check(); RequireDesktop(); return canvas; }

        public int Send(NativePointerEvent[] events, Request request)
        {
            int accepted = 0;
            foreach (var value in events)
            {
                RequireDesktop();
                bool up = (value.Flags & 4) != 0, down = (value.Flags & 2) != 0;
                if (down) NativeClientPoint.RequirePressSource(receiver.Handle);
                var currentFrame = Native.Bounds(root.Handle);
                if (!up && currentFrame.Size != frame.Size)
                    throw new Failure("snapshot_expired", "the directed drag window resized during input");
                var projected = new NativePointerPoint(value.X + currentFrame.X - frame.X,
                                                       value.Y + currentFrame.Y - frame.Y);
                var screen = position.MessagePoint(projected, up, currentFrame.X, currentFrame.Y, p => p);
                try
                {
                    if (down)
                    {
                        RequireFrame();
                        // DOWN can do synchronous layout, selection and capture
                        // work. Give both gesture edges the same bounded allowance
                        // as a click. The owner clamps it to the request deadline.
                        pair.Press(500, request);
                    }
                    else pair.Continue(screen, up, request);
                }
                catch (DirectedNotSent) { throw; }
                catch (Failure failure)
                {
                    if (failure.Code == "execution_unknown") throw new NativeAppDragUncertain(failure.Message);
                    if (failure.Code == "stale_target") throw new NativeDragRecipientGone();
                    throw;
                }
                accepted++;
            }
            return accepted;
        }
    }
}
