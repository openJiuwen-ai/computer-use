// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeWindowsPointer : INativeWindowPointProvider
    {
        public INativeWindowPoint ResolvePoint(Dictionary<string, object> target, string[] within,
                                               Dictionary<string, object> parameters, Request request)
        {
            object pixel = target["capture"] == null ? null : Wire.Obj("x", parameters["x"], "y", parameters["y"]);
            bool single = !parameters.ContainsKey("count") || Convert.ToInt32(parameters["count"]) == 1;
            return new ClientPoint(this, target, within, pixel, parameters.ContainsKey("direction"), request, single);
        }

        internal NativePointerPoint DragOrigin(Dictionary<string, object> target, Request request, out Window receiver)
        {
            var origin = new ClientPoint(this, target, new string[0], null, false, request);
            receiver = origin.Receiver;
            return origin.Location;
        }

        sealed partial class ClientPoint : INativeCapturedClick, INativeWindowPair, INativePointerEntry, INativePointerDelivery
        {
            [DllImport("user32.dll", EntryPoint = "GetClassLongPtrW")]
            static extern UIntPtr GetClassLongPtr(IntPtr hwnd, int index);
            readonly NativeWindowsPointer source;
            readonly Dictionary<string, object> target;
            readonly string[] within;
            readonly object pixel;
            readonly bool wheel, single;
            Window root, receiver;
            DirectedInputClient pair;
            readonly PointerDelivery delivery = new PointerDelivery();
            public PointerDelivery Delivery { get { return delivery; } }
            Request currentRequest;
            NativePointerPoint location;
            internal NativePointerPoint Location { get { return location; } }
            internal Window Receiver { get { return receiver; } }

            internal ClientPoint(NativeWindowsPointer source, Dictionary<string, object> target, string[] within,
                                 object pixel, bool wheel, Request r, bool single = true)
            {
                this.source = source;
                this.target = target;
                this.within = within;
                this.pixel = pixel;
                this.wheel = wheel;
                this.single = single;
                Refresh(r);
            }
            public bool DoubleClicks { get { return (GetClassLongPtr(receiver.Handle, -26).ToUInt64() & 8) != 0; } }

            public void Refresh(Request r)
            {
                var window = new NativeUiaBoundary(source.windows).Validate(target, within, r).Native;
                if (!Native.IsWindowVisible(window.Handle) || Native.IsIconic(window.Handle))
                    throw new Failure("input_unavailable", "window-directed mouse input requires a visible client area");
                if (!Native.GenerationTrackingAvailable)
                    throw new Failure("input_unavailable", "the original mouse recipient lifetime cannot be tracked");
                if (root != null)
                {
                    root.Validate();
                    receiver.Validate();
                    if (root.Handle != window.Handle || root.Generation != window.Generation)
                        throw new Failure("input_unavailable", "the original click interaction window changed");
                }
                var frame = Native.Bounds(window.Handle);
                var point = source.Locate(target, pixel, r, directed: true);
                var screen = new Native.POINT { X = point.X, Y = point.Y };
                var hit = NativeClientPoint.Receiver(window, screen, r);
                if (receiver != null && (hit.Handle != receiver.Handle || hit.Generation != receiver.Generation))
                    throw new Failure("input_unavailable", "the client point now belongs to a different control");
                if (target["node"] != null)
                {
                    var node = source.windows.Node((string)target["node"], (string)target["surface"], r);
                    // The client HWND is already checked for real input
                    // availability. A UIA disabled hint can rule out Invoke
                    // without preventing the app from receiving a click.
                    // Prefer an interior point corroborated by the local UIA branch.
                    var owner = UiaElement.FromHandle(hit.Handle);
                    if (owner == null || NativeReadStore.Runtime(owner) != node.Runtime)
                    {
                        var desktop = source.ElementHit(node, point, r);
                        if (!desktop.Confirmed)
                        {
                            // A row's center may be a separately operable cell.
                            // Only an element has alternative interior points.
                            // Filter them against a single live snapshot per
                            // level and keep the original receiving HWND.
                            var box = source.ElementBounds(node, r);
                            var alternatives = NativeElementHit.Alternatives(point, new[] { box });
                            bool embedded = owner != null && Native.BackgroundDocumentSource(hit.Handle);
                            var provider = source.windows.NativeHandle(node.Element, r);
                            bool sameSurface = provider == hit.Handle || provider == IntPtr.Zero ||
                                Native.Inside(provider, hit.Handle);
                            if (embedded)
                            {
                                if (provider != IntPtr.Zero && !sameSurface && Native.PID(provider) == hit.Pid)
                                {
                                    var branch = DocumentAt(owner, provider, point, r);
                                    if (branch != null) owner = branch;
                                    // A renderer may expose a separate accessibility
                                    // HWND even when its UIA subtree is clipped.
                                    sameSurface = branch != null || Native.Inside(hit.Handle, provider);
                                }
                            }
                            bool otherAction;
                            var local = LocalElementHit(node.Element, node.Runtime, owner, ref point, alternatives, r,
                                                        !wheel, out otherAction);
                            bool moved = screen.X != point.X || screen.Y != point.Y;
                            if (!moved && !desktop.AllowsLocalPoint(local, sameSurface && box != null &&
                                    NativePointerCapture.Contains(box, point), otherAction))
                                throw new Failure("input_unavailable", "no client point belongs to the selected UIA element");
                            if (moved)
                            {
                                screen = new Native.POINT { X = point.X, Y = point.Y };
                                var current = NativeClientPoint.Receiver(window, screen, r);
                                if (current.Handle != hit.Handle || current.Generation != hit.Generation)
                                    throw new Failure("input_unavailable", "the alternative point belongs to another control");
                            }
                        }
                    }
                }
                if (Native.Bounds(window.Handle) != frame)
                    throw new Failure("input_unavailable", "the window moved during client point resolution");
                NativeInputAccess.RequireWindow(hit.Handle);
                hit.Validate();
                var client = NativeClientPoint.Client(hit.Handle, screen);
                NativeClientPoint.Pack(client.X, client.Y);
                currentRequest = r;
                location = point;
                root = window;
                receiver = hit;
                if (capturedSource != null && !CommandSource(capturedSource.Handle))
                    throw new Failure("input_unavailable", "the captured command left the original receiving surface");
                r.Check();
            }

            public NativeCapturedAction DefaultClick(Request r)
            {
                // These HWND button controls treat the entire checkbox client as one target.
                // Custom drawing surfaces keep their coordinate route and do not need a UIA provider.
                bool embedded = Native.BackgroundDocumentSource(receiver.Handle);
                if (target["node"] != null)
                {
                    if (!embedded) return null;
                    var node = source.windows.Node((string)target["node"], (string)target["surface"], r);
                    if (!NativeWindowDocument.EditorRole(node.Element)) return null;
                    return SharedAction(r, true, node);
                }
                if (Native.WpfSource(receiver.Handle) || embedded)
                    return SharedAction(r, embedded, null);
                string cls = Native.Class(receiver.Handle);
                if (!String.Equals(cls, "Button", StringComparison.OrdinalIgnoreCase) &&
                    !cls.StartsWith("WindowsForms10.BUTTON.", StringComparison.OrdinalIgnoreCase))
                    return null;
                var activate = NativeUiaObjects.CapturedCheckBox(receiver.Handle, r);
                return activate == null ? null : new NativeCapturedAction(NativeClickAction.LegacyDefault, activate);
            }

            public string EntryEffect { get { return pair == null ? null : pair.EntryEffect; } }
            public void CancelPair()
            {
                if (pair != null && !pair.Cancel(currentRequest))
                    throw new Failure("execution_unknown", "the original click capture could not be confirmed");
            }

            public void Send(uint message, int buttons, int timeout, Action entering)
            {
                bool localWheel = wheel && NativeClientPoint.NeedsCapturedEntry(receiver.Handle);
                root.Validate();
                receiver.Validate();
                if (!Native.Inside(root.Handle, receiver.Handle))
                    throw new Failure("stale_target", "the original mouse recipient left its window");
                if (!wheel)
                {
                    if (buttons != 0)
                    {
                        pair = new DirectedInputClient(source.pair, (string)target["surface"], root, receiver);
                        pair.Mouse(message, location, currentRequest, delivery, single: single);
                    }
                    entering();
                    if (buttons != 0) pair.Press(timeout, currentRequest);
                    else pair.Up(timeout, currentRequest);
                    return;
                }
                if (localWheel ||
                    Native.GetForegroundWindow() != root.Handle && DirectedQueueState.ForegroundModifiers)
                {
                    NativeClientPoint.Pack(location.X, location.Y);
                    pair = new DirectedInputClient(source.pair, (string)target["surface"], root, receiver);
                    pair.Wheel(location, buttons >> 16, message, currentRequest, delivery);
                    entering();
                    pair.Press(timeout, currentRequest);
                    return;
                }
                // The wheel uses signed screen coordinates. DefWindowProc owns parent propagation.
                var screen = new Native.POINT { X = location.X, Y = location.Y };
                var coordinates = NativeClientPoint.Pack(screen.X, screen.Y);
                // A plain wheel has no pressed state or capture to reserve.
                // Keep the direct route, including when posting is unavailable.
                var preparation = DirectedMessagePoint.Prepare(root, receiver, screen, 0, timeout);
                if (preparation == MessagePointPreparation.Posted)
                {
                    delivery.MessagePoint(true);
                    currentRequest.Effect = true;
                }
                if (preparation != MessagePointPreparation.Skipped)
                {
                    Refresh(currentRequest);
                    coordinates = NativeClientPoint.Pack(location.X, location.Y);
                    timeout = (int)Math.Max(1, Math.Min(timeout, currentRequest.Deadline - Wire.Now));
                }
                UIntPtr result;
                entering();
                if (Native.SendMessageTimeoutRaw(receiver.Handle, message, new IntPtr(buttons), coordinates,
                                                 1 | 2 | 32, (uint)timeout, out result) == IntPtr.Zero)
                    throw new Failure("execution_unknown", "the original window did not acknowledge the mouse message");
            }
        }
    }
}
