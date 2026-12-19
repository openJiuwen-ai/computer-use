// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Threading;

namespace ComputerUse.Windows
{
    // Single writer for DOWN, MOVE, UP and cancellation. Anonymous stdio is
    // created by the stable driver. UIA worker replacement cannot kill this
    // owner in the middle of the application's window procedure.
    internal sealed class DirectedInputHost
    {
        readonly TextReader input;
        readonly TextWriter output;
        readonly Func<bool> supervised;
        readonly BlockingCollection<string> requests = new BlockingCollection<string>(1);

        internal DirectedInputHost(TextReader input = null, TextWriter output = null, Func<bool> supervised = null)
        {
            this.input = input ?? Console.In;
            this.output = output ?? Console.Out;
            this.supervised = supervised ?? (() => true);
        }

        // Keep clipboard, takeover and release receipts local to a single
        // pair. The same supervised sender serializes all reservations.
        sealed class Reservation
        {
            readonly TextWriter output;
            readonly BlockingCollection<string> requests;

            internal Reservation(TextWriter output, BlockingCollection<string> requests)
            {
                this.output = output;
                this.requests = requests;
            }
            internal bool Active { get { return active != null; } }
            internal string Id { get { return active == null ? lastId : active.Id; } }
            internal bool Retiring { get { return retiring; } }
            internal bool Clean { get { return cleanup == null; } }

            internal Dictionary<string, object> Reply(Dictionary<string, object> frame, Func<bool> connected)
            {
                if (retiring) throw cleanup;
                return Wire.Obj("ok", Dispatch(frame, connected), "borrowed", active != null && active.Borrowed,
                                "capture", active == null ? "0" : active.LastCapture,
                                "prepare", active != null && active.LocalEntry,
                                "queuedButtons", active != null && active.QueuedButtons,
                                "handoff", active != null && active.NeedsHandoff);
            }

            internal void Close()
            {
                Finish(false);
                try { EndClipboard(); }
                catch (Exception error) { cleanup = new Failure("execution_unknown", error.Message); }
            }

            DirectedPair active;
            string lastId;
            bool interrupted, retiring, captureUnknown;
            string nestedCancellation;
            Failure cleanup;
            NativeClipboardWin32 clipboard;
            string clipboardId;
            double clipboardUntil;

            void EndClipboard()
            {
                var backup = clipboard;
                clipboard = null;
                if (backup != null) backup.FinishBackup();
            }

            object Clipboard(string op, string id, Dictionary<string, object> command, double remaining)
            {
                if (op == "endClipboard")
                {
                    Wire.Keys(command, "op,id");
                    if (clipboardId != id) throw new Failure("stale_target", "clipboard backup ended");
                    EndClipboard();
                    return true;
                }
                Wire.Keys(command, op == "protectClipboard" ? "op,id,owner,sequence,source" : "op,id,owner,sequence");
                var handle = new IntPtr(Int64.Parse(Wire.Str(command, "owner")));
                var sequence = (uint)Wire.Num(command, "sequence", 0, UInt32.MaxValue, true);
                if (remaining <= 0 || active != null && (!active.Pasting || active.Id != id))
                    throw new Failure("input_unavailable", "the clipboard backup cannot start during another input");
                if (active == null && id == lastId)
                    throw new Failure("stale_target", "the document paste already ended");
                if (op == "protectClipboard")
                {
                    if (clipboard != null || id == clipboardId)
                        throw new Failure("busy", "another clipboard backup is active");
                    var request = new Request(CancellationToken.None, (int)Math.Min(2500, Math.Max(1, remaining)));
                    var consumer = DirectedPair.Bind(Wire.Object(command["source"]));
                    if (active != null && !active.OwnsPaste(consumer))
                        throw new Failure("stale_target", "local paste must retain its document receiver");
                    var backup = new NativeClipboardWin32();
                    object reservation;
                    try { reservation = backup.Backup(id, handle, consumer, request, document: active != null); }
                    catch { backup.Dispose(); throw; }
                    clipboardId = id;
                    clipboardUntil = NativeDragSession.Uptime + remaining + 1000;
                    clipboard = backup;
                    return reservation;
                }
                if (clipboardId != id || clipboard == null)
                    throw new Failure("stale_target", "clipboard backup ended before publication");
                clipboard.Confirm(handle, sequence);
                return (long)sequence;
            }

            void Finish(bool takeover)
            {
                if (active == null) return;
                lastId = active.Id;
                interrupted = takeover;
                cleanup = null;
                try { active.Cancel(takeover); }
                catch (Exception e) { cleanup = new Failure("execution_unknown", "directed cleanup unconfirmed: " + e.Message); }
                finally
                {
                    // A hung UI thread can still own a non-click-through window.
                    // Return the failed cleanup receipt, then exit this SDK owner
                    // so Windows destroys its HWND. Never reuse it for a new pair.
                    retiring = active.CleanupRunning;
                    captureUnknown = active.CaptureUnknown;
                    nestedCancellation = active.NestedCancellation;
                    active = null;
                }
            }

            internal void Poll()
            {
                if (clipboard != null && NativeDragSession.Uptime >= clipboardUntil) EndClipboard();
                if (active == null) return;
                bool revoked = active.TakenOver;
                if (revoked || NativeDragSession.Uptime >= active.Deadline ||
                    active.Menu != null && active.Menu.Closed)
                    Finish(revoked);
            }

            object Dispatch(Dictionary<string, object> frame, Func<bool> connected)
            {
                Wire.Keys(frame, "command,until,timeout");
                var command = Wire.Object(frame["command"]);
                string op = Wire.Str(command, "op"), id = Wire.Str(command, "id");
                double until = Wire.Num(frame, "until", 0, Double.MaxValue);
                double remaining = until - NativeDragSession.Uptime;
                int timeout = (int)Math.Min(Wire.Num(frame, "timeout", 1, 500, true), Math.Max(1, remaining));
                if (op == "protectClipboard" || op == "confirmClipboard" || op == "endClipboard")
                    return Clipboard(op, id, command, remaining);
                if (op == "cancel")
                {
                    Wire.Keys(command, "op,id");
                    if (active != null && id == active.Id) Finish(active.TakenOver);
                    if (id != lastId) throw new Failure("stale_target", "directed cleanup owner changed");
                    if (id == clipboardId) EndClipboard();
                    if (cleanup != null) throw cleanup;
                    if (nestedCancellation != null)
                        return Wire.Obj("confirmed", !captureUnknown, "nestedCancellation", nestedCancellation);
                    return !captureUnknown;
                }
                if (remaining <= 0) throw new DirectedNotSent("deadline_exceeded", "directed command expired before dispatch");
                if (op == "reserve")
                {
                    if (active != null || clipboard != null) throw new Failure("busy", "a directed input is still active");
                    if (id == lastId) throw new Failure("stale_target", "the directed pair already ended");
                    active = new DirectedPair(command, beforeButton: BeforeButton);
                    return true;
                }
                if (active == null || active.Id != id)
                {
                    if (id == lastId && interrupted) throw new InputTakenOver();
                    throw new DirectedNotSent("stale_target", "directed pair ended; no input repeated");
                }
                var pair = active;
                bool entered = false;
                try
                {
                    if (op == "menuItem") return active.SelectMenu(command, until, connected);
                    if (op == "prepare")
                    {
                        var preparation = active.Prepare(command, until, connected);
                        if (preparation != null) return preparation;
                    }
                    else active.Execute(command, timeout, current => {
                        Pressing(current);
                        entered = true;
                    }, new DirectedDeadline(Math.Min(until, active.Deadline), connected));
                }
                catch (InputTakenOver) { Finish(true); throw; }
                catch (Failure error)
                {
                    var known = DirectedNotSent.FromOwner(error, op, entered, pair.PostedPoint);
                    if (known != error) throw known;
                    throw;
                }
                finally { if (active != null && active.Ended) Finish(false); }
                if (cleanup != null && id == lastId) throw cleanup;
                if (op == "press" && pair.ModifierDelivery != null)
                    return Wire.Obj("modifierDelivery", pair.ModifierDelivery, "posted", pair.AcceleratorPosted);
                if (pair.PostedPoint) return Wire.Obj("point", true);
                return true;
            }

            void BeforeButton(DirectedDeadline limit)
            {
                // Only the sender selects a queue-backed route. Give its peer
                // a chance to associate while the target is still inactive,
                // before either process borrows a button or obtains capture.
                int wait = limit.Remaining(NativeDragSession.Uptime, 500);
                output.WriteLine(Wire.Json(Wire.Obj("beforeButton", active.Id)));
                output.Flush();
                string reply;
                if (!requests.TryTake(out reply, wait + 500))
                    throw new DirectedNotSent("input_unavailable", "directed button owner disconnected");
                var state = Wire.Object(Wire.Serializer().DeserializeObject(reply));
                if (Wire.Str(state, "id") != active.Id)
                    throw new DirectedNotSent("stale_target", "directed button owner changed");
                if (state.ContainsKey("code"))
                    throw new DirectedNotSent(Wire.Str(state, "code"), Wire.Str(state, "detail"));
                limit.Remaining(NativeDragSession.Uptime, 500);
            }

            // Transfer the cleanup obligation before DOWN without reporting
            // a successful dispatch or authorizing another input attempt.
            void Pressing(DirectedPair pair)
            {
                // Queue setup can outlive the worker's publication check.
                if (pair.Pasting && (clipboard == null || clipboardId != pair.Id || !clipboard.ConfirmedPublication))
                    throw new Failure("input_unavailable", "clipboard changed before the paste chord; no key sent");
                Entering(pair);
            }

            void Entering(DirectedPair pair)
            {
                output.WriteLine(Wire.Json(Wire.Obj("entering", pair.Id, "borrowed", pair.Borrowed)));
                output.Flush();
            }
        }

        void Receive(BlockingCollection<string> requests)
        {
            try
            {
                string line;
                while ((line = input.ReadLine()) != null)
                {
                    requests.Add(line);
                    NativeDesktopEvents.DirectedWake.Set();
                }
            }
            catch (IOException) { }
            catch (ObjectDisposedException) { }
            finally
            {
                requests.CompleteAdding();
                NativeDesktopEvents.DirectedWake.Set();
            }
        }

        internal int Run(int driverId)
        {
            using (var parent = new DirectedInputPeer(driverId))
            {
                Func<bool> connected = () => supervised() && !requests.IsAddingCompleted && !parent.HasExited;
                new Thread(() => Receive(requests)) { IsBackground = true, Name = "Directed pair reader" }.Start();
                output.WriteLine(Wire.Json(Wire.Obj("ready", true)));
                output.Flush();
                var gesture = new Reservation(output, requests);
                var operation = new Reservation(output, requests);
                var menu = new Reservation(output, requests);
                try
                {
                    while (!operation.Retiring && !gesture.Retiring && !menu.Retiring && connected())
                    {
                        string raw;
                        // Activation can put a real MOVE on the captured
                        // receiver even when the physical pointer is still.
                        // Wake immediately, then use the same owner checks
                        // as a regular command. Keep polling for pipe loss.
                        bool active = gesture.Active || operation.Active || menu.Active;
                        if (active && requests.Count == 0)
                            NativeDesktopEvents.DirectedWake.WaitOne(20);
                        bool received = requests.TryTake(out raw, active ? 0 : 200);
                        if (!connected()) break;
                        gesture.Poll();
                        operation.Poll();
                        menu.Poll();
                        if (!received) continue;
                        object reply;
                        try
                        {
                            var frame = Wire.Object(Wire.Serializer().DeserializeObject(raw));
                            var command = Wire.Object(frame["command"]);
                            var slot = DirectedReservation.Choose(command, operation, gesture, menu, entry => entry.Id);
                            reply = slot.Reply(frame, connected);
                        }
                        catch (Exception e)
                        {
                            var failure = e as Failure;
                            reply = Wire.Obj("code", failure == null ? "execution_unknown" : failure.Code,
                                             "detail", e.Message, "takeover", e is InputTakenOver, "notSent", e is DirectedNotSent,
                                             "pointPosted", e is DirectedNotSent ? ((DirectedNotSent)e).PointPosted : null);
                        }
                        output.WriteLine(Wire.Json(reply));
                        output.Flush();
                    }
                }
                catch (IOException) { /* Driver exited while a reply was in flight. */ }
                finally
                {
                    try
                    {
                        try { operation.Close(); }
                        finally { menu.Close(); }
                    }
                    finally { gesture.Close(); }
                }
                return operation.Clean && gesture.Clean && menu.Clean ? 0 : 2;
            }
        }
    }
}
