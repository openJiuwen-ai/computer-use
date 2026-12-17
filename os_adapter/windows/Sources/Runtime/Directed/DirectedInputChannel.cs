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
        string current;
        bool persistent, menuPrepared, menuOpen, clipboard, closed;
        DirectedPair recovery;
        bool submitted, activating, entered, acknowledged, releasing, borrowed, recovered;
        Failure disconnected;

        Dictionary<string, object> Receive(int milliseconds)
        {
            var pending = reader.ReadLineAsync();
            if (!pending.Wait(milliseconds) || pending.Result == null)
                throw new IOException("the directed pair owner did not acknowledge the request");
            return Wire.Object(Wire.Serializer().DeserializeObject(pending.Result));
        }

        void Start(Request request)
        {
            if (process != null) return;
            if (DirectedInputGuard.Endpoint != null)
            {
                // An explicitly supervised client must not quietly start
                // an unsupervised owner if its supervisor is unavailable.
                int wait = (int)Math.Max(1, Math.Min(1500, request.Deadline - Wire.Now));
                process = DirectedInputGuard.Connect(wait, out reader, out writer);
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
            int timeout = (int)Math.Max(1, Math.Min(3000, request.Deadline - Wire.Now));
            if (!Wire.Bool(Receive(timeout), "ready")) throw new IOException("directed pair owner unavailable");
        }

        internal bool HasHeldPair
        {
            get { lock (gate) return current != null && persistent; }
        }
        internal bool MenuOpen
        {
            get { lock (gate) return current != null && menuOpen; }
        }

        internal void EndMenu()
        {
            lock (gate)
            {
                if (!menuOpen) return;
                menuOpen = false;
                EndRequest();
            }
        }

        internal bool OwnerExited()
        {
            lock (gate)
            {
                if (process != null && process.HasExited) Disconnect();
                return current != null && process == null;
            }
        }

        bool FinishRecovered()
        {
            bool confirmed = recovery == null || !recovery.CaptureUnknown;
            Forget();
            return confirmed;
        }

        void Forget()
        {
            current = null;
            clipboard = persistent = menuPrepared = menuOpen = false;
            var previous = recovery;
            recovery = null;
            submitted = activating = entered = acknowledged = releasing = borrowed = recovered = false;
            if (previous != null) previous.CloseRecovery();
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
                bool finishing = op == "cancel" || op == "endClipboard";
                if (finishing && id == current && recovered) return FinishRecovered();
                if (disconnected != null) throw disconnected;
                DirectedDeadline.BeforeWrite(request);
                if (op == "menuContains")
                {
                    Wire.Keys(command, "op,id,site,menu");
                    return menuOpen && current == id && recovery.Menu.Contains(
                        new IntPtr(Int64.Parse(Wire.Str(command, "site"))),
                        new IntPtr(Int64.Parse(Wire.Str(command, "menu"))));
                }
                if (op == "returnMenu")
                {
                    Wire.Keys(command, "op,id");
                    // Another operation may already have returned this menu.
                    // Never cancel a replacement pair on a stale worker token.
                    if (!menuOpen || id != current) return false;
                    EndMenu();
                    return true;
                }
                // The only combined operation is a protected Ctrl+V on
                // the same document lease. Its cancel closes both resources.
                bool clip = op == "protectClipboard" || op == "confirmClipboard" || op == "endClipboard";
                bool nested = clip && !finishing && id == current && recovery != null && recovery.Pasting;
                bool opening = op == "reserve" || op == "protectClipboard" && !nested;
                if (opening && menuOpen) EndMenu();
                if (opening ? current != null : id != current || !nested && clip != clipboard)
                    throw new Failure("stale_target", "directed pair does not belong to the active owner");
                var shadow = op == "reserve" ? new DirectedPair(command, recoveryOnly: true) : null;
                Dictionary<string, object> reply;
                try
                {
                    if (process != null && process.HasExited) Disconnect();
                    if (disconnected != null) throw disconnected;
                    // The worker still owns its independent snapshot if only
                    // the standby failed. Never start a new standby mid-paste.
                    if (finishing && process == null && recovered) return FinishRecovered();
                    if (!opening && process == null)
                        throw new Failure("execution_unknown", "the original directed owner exited");
                    Start(request);
                    DirectedDeadline.BeforeWrite(request);
                    double budget = request.Deadline - Wire.Now;
                    if (op == "prepare" || op == "press") submitted = true;
                    if (op == "menuItem")
                    {
                        if (recovery == null || recovery.Menu == null || !menuPrepared)
                            throw new Failure("stale_target", "the original menu owner is unavailable");
                        // If the worker dies during this transition, cancel
                        // it at the request boundary instead of retaining it.
                        menuOpen = false;
                        recovery.Menu.Arm();
                    }
                    if (op == "up" || op == "cancel") releasing = true;
                    writer.WriteLine(Wire.Json(Wire.Obj("command", command, "timeout", timeout,
                                                       "until", NativeDragSession.Uptime + budget)));
                    var until = Wire.Now + Math.Min(2500, Math.Max(1, budget) + 750);
                    reply = Receive((int)Math.Max(1, until - Wire.Now));
                    if ((op == "press" || op == "prepare") && reply.ContainsKey("beforeButton"))
                    {
                        if (recovery == null || Wire.Str(reply, "beforeButton") != current)
                            throw new IOException("unexpected directed queue owner");
                        // Still before DOWN. Return the reason to the same
                        // sender so it can attest that it did not dispatch.
                        var prepared = Wire.Obj("id", current);
                        try
                        {
                            request.Check();
                            recovery.PrepareRecovery();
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
                    if ((op == "press" || op == "prepare") && reply.ContainsKey("entering"))
                    {
                        if (Wire.Str(reply, "entering") != current) throw new IOException("unexpected press owner");
                        if (op == "prepare") activating = true;
                        else
                        {
                            entered = true;
                            borrowed = Wire.Bool(reply, "borrowed");
                        }
                        reply = Receive((int)Math.Max(1, until - Wire.Now));
                    }
                }
                catch (Failure) { throw; }
                catch (Exception error)
                {
                    // EOF requests best-effort cancellation in the owner. Do
                    // not spawn a second sender while delivery is uncertain.
                    Disconnect();
                    var failure = new Failure(opening ? "input_unavailable" : "execution_unknown",
                        "directed owner unavailable; no event replayed: " + error.Message);
                    // A startup failure before reserve created no input. A
                    // failed cleanup or an owner still running is latched by
                    // Disconnect itself, independently of this request.
                    if (current != null && !recovered && disconnected == null) disconnected = failure;
                    throw failure;
                }
                if (finishing) Forget();
                if (!reply.ContainsKey("ok"))
                {
                    if (Wire.Bool(reply, "takeover")) throw new InputTakenOver();
                    if (Wire.Bool(reply, "notSent"))
                    {
                        if (op == "press") entered = false;
                        if (op == "up") releasing = false;
                        throw DirectedNotSent.FromWire(reply);
                    }
                    throw new Failure(Wire.Str(reply, "code"), Wire.Str(reply, "detail"));
                }
                if (opening)
                {
                    recovery = shadow;
                    current = id;
                    clipboard = clip;
                    if (clip) return reply["ok"];
                    if (recovery.Document)
                    {
                        // Text goes directly from the UIA worker to the
                        // document. Pin both cleanup peers before activation.
                        using (var self = Process.GetCurrentProcess())
                            return Wire.Obj("owner", process.Id, "driver", self.Id);
                    }
                    persistent = Wire.Str(command, "kind") == "drag";
                    bool queuedButtons = Wire.Bool(reply, "queuedButtons");
                    if (persistent || queuedButtons)
                        return Wire.Obj("entry", Wire.Bool(reply, "prepare"), "handoff", Wire.Bool(reply, "handoff"),
                                        "queuedButtons", queuedButtons);
                    return Wire.Bool(reply, "prepare");
                }
                if (clip) return reply["ok"];
                if (op == "prepare" && recovery.Menu != null)
                {
                    menuPrepared = true;
                    return activating;
                }
                if (op == "menuItem")
                {
                    var popup = new IntPtr(Int64.Parse(Wire.Str(reply, "ok")));
                    if (popup != IntPtr.Zero)
                    {
                        recovery.Menu.Remember(popup, new IntPtr(Int64.Parse(Wire.Str(command, "sub"))),
                                               new IntPtr(Int64.Parse(Wire.Str(command, "site"))));
                        menuOpen = true;
                    }
                    return menuOpen;
                }
                if (op == "press")
                {
                    acknowledged = true;
                    borrowed = Wire.Bool(reply, "borrowed");
                }
                // Record the sender's completed step, never a guess made
                // from the target's state after a crash.
                if (op == "press" || op == "move")
                    recovery.RememberCapture(new IntPtr(Int64.Parse(Wire.Str(reply, "capture"))), request.Deadline - Wire.Now);
                if (op == "up" && !recovery.Document || op == "press" && recovery.Single) Forget();
                return reply["ok"];
            }
        }

        internal void EndRequest()
        {
            lock (gate)
            {
                if (current == null || persistent || menuOpen) return;
                // UIA worker death, an unreturned message or a cancelled RPC.
                // The owner knows whether UP was entered and cannot send it twice.
                Call(Wire.Obj("command", Wire.Obj("op", clipboard ? "endClipboard" : "cancel", "id", current), "timeout", 500),
                     new Request(CancellationToken.None, 700));
            }
        }

        void Disconnect()
        {
            try { if (writer != null) writer.Dispose(); }
            catch (IOException) { }
            finally { writer = null; reader = null; }
            if (process != null)
            {
                try
                {
                    if (!process.WaitForExit(1200))
                    {
                        disconnected = new Failure("execution_unknown", "directed owner did not exit within its cleanup allowance");
                        return;
                    }
                    int status = process.ExitCode;
                    if (status == 2)
                    {
                        disconnected = new Failure("execution_unknown", "original input owner could not confirm cleanup");
                        return;
                    }
                    if (status != 0 && submitted && recovery != null)
                        recovery.Recover(entered, acknowledged, releasing, borrowed, activating);
                    recovered = current != null;
                }
                catch (NativeWindowEnded) { recovered = true; }
                catch (Exception e) { disconnected = new Failure("execution_unknown", "directed owner recovery failed: " + e.Message); }
                finally
                {
                    process.Dispose();
                    process = null;
                    if (recovery != null) recovery.CloseRecovery();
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
