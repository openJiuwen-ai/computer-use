// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using System.Threading;

namespace ComputerUse.Windows
{
    // The stable driver owns this private pipe. There is no listener, service,
    // desktop-wide input filter, or executable installed in the target.
    internal sealed class DirectedInputChannel : IDisposable
    {
        readonly object gate = new object();
        DirectedInputPeer process;
        StreamWriter writer;
        StreamReader reader;
        // One process, one serialized stream. An unrelated RPC has its own
        // cleanup and progress, distinct from a drag that spans requests.
        sealed class Reservation
        {
            internal string Current;
            internal bool MenuPrepared, MenuOpen, Clipboard;
            internal DirectedPair Recovery;
            internal bool Submitted, Entered, Acknowledged, Releasing, Borrowed, Recovered;

            internal void Forget()
            {
                Current = null;
                Clipboard = MenuPrepared = MenuOpen = false;
                var previous = Recovery;
                Recovery = null;
                Submitted = Entered = Acknowledged = Releasing = Borrowed = Recovered = false;
                if (previous != null) previous.CloseRecovery();
            }

            internal bool FinishRecovered()
            {
                bool confirmed = Recovery == null || !Recovery.CaptureUnknown;
                Forget();
                return confirmed;
            }

            internal void Disconnected(int status)
            {
                try
                {
                    if (status != 0 && Submitted && Recovery != null)
                        Recovery.Recover(Entered, Acknowledged, Releasing, Borrowed);
                    Recovered = Current != null;
                }
                catch (NativeWindowEnded) { Recovered = true; }
                finally { if (Recovery != null) Recovery.CloseRecovery(); }
            }
        }
        readonly Reservation gesture = new Reservation(), operation = new Reservation(), menu = new Reservation();
        bool closed;
        Failure disconnected;

        Dictionary<string, object> Receive(int milliseconds)
        {
            var pending = reader.ReadLineAsync();
            if (!pending.Wait(milliseconds) || pending.Result == null)
                throw new IOException("the directed pair owner did not acknowledge the request");
            return Wire.Object(Wire.Serializer().DeserializeObject(pending.Result));
        }

        void Start(Request request, double setupUntil)
        {
            if (process != null) return;
            if (DirectedInputGuard.Supervised)
            {
                // An explicitly supervised client must not quietly start
                // an unsupervised owner if its supervisor is unavailable.
                process = DirectedInputGuard.Connect(request, out reader, out writer);
            }
            else
            {
                int parent;
                using (var self = Process.GetCurrentProcess()) parent = self.Id;
                var child = Process.Start(new ProcessStartInfo {
                    FileName = Assembly.GetExecutingAssembly().Location, Arguments = "--directed-input-owner " + parent,
                    UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true,
                    RedirectStandardOutput = true, StandardOutputEncoding = new UTF8Encoding(false)
                });
                process = new DirectedInputPeer(child);
                reader = child.StandardOutput;
                writer = new StreamWriter(child.StandardInput.BaseStream, new UTF8Encoding(false)) { AutoFlush = true };
            }
            int timeout = (int)Math.Max(1, setupUntil - Wire.Now);
            if (!Wire.Bool(Receive(timeout), "ready")) throw new IOException("directed pair owner unavailable");
        }

        internal bool HasHeldPair
        {
            get { lock (gate) return gesture.Current != null; }
        }
        internal bool MenuOpen
        {
            get { lock (gate) return menu.Current != null && menu.MenuOpen; }
        }

        internal void EndMenu()
        {
            lock (gate)
            {
                if (!menu.MenuOpen) return;
                menu.MenuOpen = false;
                Finish(menu);
            }
        }

        internal bool OwnerExited()
        {
            lock (gate)
            {
                if (process != null && process.HasExited) Disconnect();
                return (operation.Current != null || gesture.Current != null || menu.Current != null) && process == null;
            }
        }

        public object Call(Dictionary<string, object> parameters, Request request)
        {
            Wire.Keys(parameters, "command,timeout");
            var command = Wire.Object(parameters["command"]);
            var id = Wire.Str(command, "id");
            int timeout = (int)Wire.Num(parameters, "timeout", 1, 500, true);
            string op = Wire.Str(command, "op");
            lock (gate)
            {
                if (closed) throw new Failure("input_unavailable", "directed owner closed");
                var slot = DirectedReservation.Choose(command, operation, gesture, menu, entry => entry.Current);
                bool finishing = op == "cancel" || op == "endClipboard";
                if (finishing && id == slot.Current && slot.Recovered) return slot.FinishRecovered();
                if (disconnected != null) throw disconnected;
                DirectedDeadline.BeforeWrite(request);
                if (op == "menuContains")
                {
                    Wire.Keys(command, "op,id,site,menu");
                    return slot.MenuOpen && slot.Current == id && slot.Recovery.Menu.Contains(
                        new IntPtr(Int64.Parse(Wire.Str(command, "site"))),
                        new IntPtr(Int64.Parse(Wire.Str(command, "menu"))));
                }
                if (op == "returnMenu")
                {
                    Wire.Keys(command, "op,id");
                    // Another operation may already have returned this menu.
                    // Never cancel a replacement pair on a stale worker token.
                    if (!slot.MenuOpen || id != slot.Current) return false;
                    EndMenu();
                    return true;
                }
                // The only combined operation is a protected Ctrl+V on
                // the same addressed lease. Its cancel closes both resources.
                bool clip = op == "protectClipboard" || op == "confirmClipboard" || op == "endClipboard";
                bool nested = clip && !finishing && id == slot.Current && slot.Recovery != null && slot.Recovery.Pasting;
                bool opening = op == "reserve" || op == "protectClipboard" && !nested;
                if (opening && slot.MenuOpen) EndMenu();
                if (opening ? slot.Current != null : id != slot.Current || !nested && clip != slot.Clipboard)
                    throw new Failure("stale_target", "directed pair does not belong to the active owner");
                var shadow = op == "reserve" ? new DirectedPair(command, recoveryOnly: true) : null;
                Dictionary<string, object> reply;
                try
                {
                    if (process != null && process.HasExited) Disconnect();
                    if (disconnected != null) throw disconnected;
                    // The worker still owns its independent snapshot if only
                    // the standby failed. Never start a new standby mid-paste.
                    if (finishing && process == null && slot.Recovered) return slot.FinishRecovered();
                    if (!opening && process == null)
                        throw new Failure("execution_unknown", "the original directed owner exited");
                    bool coldReserve = process == null && op == "reserve";
                    double setupUntil = Math.Min(request.Deadline, Wire.Now +
                        (coldReserve ? DirectedReservation.SetupMs : DirectedReservation.ReadyMs));
                    Start(request, setupUntil);
                    DirectedDeadline.BeforeWrite(request);
                    double budget = request.Deadline - Wire.Now;
                    if (op == "prepare" || op == "press") slot.Submitted = true;
                    if (op == "menuItem")
                    {
                        if (slot.Recovery == null || slot.Recovery.Menu == null || !slot.MenuPrepared)
                            throw new Failure("stale_target", "the original menu owner is unavailable");
                        if (!Wire.Bool(command, "bar"))
                            slot.Recovery.Menu.TrackSite(new IntPtr(Int64.Parse(Wire.Str(command, "site"))),
                                                         new IntPtr(Int64.Parse(Wire.Str(command, "menu"))));
                        // If the worker dies during this transition, cancel
                        // it at the request boundary instead of retaining it.
                        slot.MenuOpen = false;
                        slot.Recovery.Menu.Arm();
                    }
                    if (op == "up" || op == "cancel") slot.Releasing = true;
                    writer.WriteLine(Wire.Json(Wire.Obj("command", command, "timeout", timeout,
                                                       "until", NativeDragSession.Uptime + budget)));
                    var until = coldReserve ? setupUntil :
                        Wire.Now + Math.Min(DirectedReservation.ReplyMs, Math.Max(1, budget) + 750);
                    reply = Receive((int)Math.Max(1, until - Wire.Now));
                    if ((op == "press" || op == "prepare") && reply.ContainsKey("beforeButton"))
                    {
                        if (slot.Recovery == null || Wire.Str(reply, "beforeButton") != slot.Current)
                            throw new IOException("unexpected directed queue owner");
                        // Still before DOWN. Return the reason to the same
                        // sender so it can attest that it did not dispatch.
                        var prepared = Wire.Obj("id", slot.Current);
                        try
                        {
                            request.Check();
                            slot.Recovery.PrepareRecovery();
                            request.Check();
                        }
                        catch (Failure e)
                        {
                            prepared["code"] = e.Code;
                            prepared["detail"] = e.Message;
                        }
                        writer.WriteLine(Wire.Json(prepared));
                        reply = Receive((int)Math.Max(1, until - Wire.Now));
                    }
                    if (op == "press" && reply.ContainsKey("entering"))
                    {
                        if (Wire.Str(reply, "entering") != slot.Current) throw new IOException("unexpected press owner");
                        slot.Entered = true;
                        slot.Borrowed = Wire.Bool(reply, "borrowed");
                        reply = Receive((int)Math.Max(1, until - Wire.Now));
                    }
                }
                catch (Failure) { throw; }
                catch (Exception error)
                {
                    // A reserve by itself cannot prepare, press or change the
                    // clipboard. Close the pipe before a fresh attempt. The
                    // idle peer can only finish its handshake and see EOF.
                    // A retained pair in any slot still needs its own cleanup.
                    bool idleReserve = op == "reserve" && operation.Current == null &&
                        gesture.Current == null && menu.Current == null;
                    Disconnect(idleReserve);
                    var failure = new Failure(opening ? "input_unavailable" : "execution_unknown",
                        "directed owner unavailable; no event replayed: " + error.Message);
                    // Disconnect latches outstanding cleanup independently
                    // of the result of this particular exchange.
                    if (slot.Current != null && !slot.Recovered && disconnected == null) disconnected = failure;
                    throw failure;
                }
                if (finishing) slot.Forget();
                if (!reply.ContainsKey("ok"))
                {
                    if (Wire.Bool(reply, "takeover")) throw new InputTakenOver();
                    if (Wire.Bool(reply, "notSent"))
                    {
                        if (op == "press") slot.Entered = false;
                        if (op == "up") slot.Releasing = false;
                        throw DirectedNotSent.FromWire(reply);
                    }
                    throw new Failure(Wire.Str(reply, "code"), Wire.Str(reply, "detail"));
                }
                if (opening)
                {
                    slot.Recovery = shadow;
                    slot.Current = id;
                    slot.Clipboard = clip;
                    if (clip) return reply["ok"];
                    if (slot.Recovery.Document)
                    {
                        // Text goes directly from the UIA worker to the
                        // document. Pin both cleanup peers before activation.
                        using (var self = Process.GetCurrentProcess())
                            return Wire.Obj("owner", process.Id, "driver", self.Id);
                    }
                    bool queuedButtons = Wire.Bool(reply, "queuedButtons");
                    if (slot == gesture || queuedButtons)
                        return Wire.Obj("entry", Wire.Bool(reply, "prepare"), "handoff", Wire.Bool(reply, "handoff"),
                                        "queuedButtons", queuedButtons);
                    return Wire.Bool(reply, "prepare");
                }
                if (clip) return reply["ok"];
                if (op == "prepare" && slot.Recovery.Menu != null) slot.MenuPrepared = true;
                if (op == "menuItem")
                {
                    var popup = new IntPtr(Int64.Parse(Wire.Str(reply, "ok")));
                    if (popup != IntPtr.Zero)
                    {
                        slot.Recovery.Menu.Remember(popup, new IntPtr(Int64.Parse(Wire.Str(command, "sub"))),
                                               new IntPtr(Int64.Parse(Wire.Str(command, "site"))));
                        slot.MenuOpen = true;
                    }
                    return slot.MenuOpen;
                }
                if (op == "press")
                {
                    slot.Acknowledged = true;
                    slot.Borrowed = Wire.Bool(reply, "borrowed");
                }
                // Record the sender's completed step, never a guess made
                // from the target's state after a crash.
                if (op == "press" || op == "move")
                    slot.Recovery.RememberCapture(new IntPtr(Int64.Parse(Wire.Str(reply, "capture"))), request.Deadline - Wire.Now);
                if (op == "up" && slot.Recovery.EndsOnUp || op == "press" && slot.Recovery.Single) slot.Forget();
                return reply["ok"];
            }
        }

        internal void EndRequest()
        {
            lock (gate)
            {
                try { Finish(operation); }
                finally { if (!menu.MenuOpen) Finish(menu); }
            }
        }

        void Finish(Reservation slot)
        {
            if (slot.Current == null) return;
            // The owner knows whether UP was entered and cannot send it twice.
            Call(Wire.Obj("command", Wire.Obj("op", slot.Clipboard ? "endClipboard" : "cancel", "id", slot.Current),
                          "timeout", 500), new Request(CancellationToken.None, 700));
        }

        void Disconnect(bool idleReserve = false)
        {
            try { if (writer != null) writer.Dispose(); }
            catch (IOException) { }
            finally { writer = null; reader = null; }
            if (process != null)
            {
                try
                {
                    if (!process.WaitForExit(idleReserve ? 0 : 1200))
                    {
                        if (!idleReserve)
                            disconnected = new Failure("execution_unknown", "directed owner did not exit within its cleanup allowance");
                        return;
                    }
                    int status = process.ExitCode;
                    if (status == 2)
                    {
                        disconnected = new Failure("execution_unknown", "original input owner could not confirm cleanup");
                        return;
                    }
                    try
                    {
                        try { operation.Disconnected(status); }
                        finally { menu.Disconnected(status); }
                    }
                    finally { gesture.Disconnected(status); }
                }
                catch (Exception e) { disconnected = new Failure("execution_unknown", "directed owner recovery failed: " + e.Message); }
                finally
                {
                    process.Dispose();
                    process = null;
                    if (disconnected != null)
                    {
                        if (operation.Recovery != null) operation.Recovery.CloseRecovery();
                        if (gesture.Recovery != null) gesture.Recovery.CloseRecovery();
                        if (menu.Recovery != null) menu.Recovery.CloseRecovery();
                    }
                }
            }
        }
        public void Dispose()
        {
            lock (gate)
            {
                if (closed) return;
                closed = true;
                Disconnect();
            }
        }
    }
}
