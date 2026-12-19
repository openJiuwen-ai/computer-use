// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Pipes;
using System.Text;
using System.Threading;

namespace ComputerUse.Windows
{
    // Private parent/worker port. Public RPC journaling and operation scopes
    // remain in Driver/NativeRuntime; no UIA object crosses this boundary.
    internal sealed class NativeDragBridge : IDisposable
    {
        readonly NativeDragSession owner;
        readonly Func<Dictionary<string, object>, Request, object> pair;
        readonly string session;
        readonly bool allowed;
        readonly Thread thread;
        readonly CancellationTokenSource stopping = new CancellationTokenSource();
        readonly object gate = new object();
        NamedPipeServerStream listener;
        bool closed;
        long grantedId;
        Request grantedRequest;
        internal readonly string Name = "cu-" + Guid.NewGuid().ToString("N");
        internal NativeDragBridge(NativeDragSession owner, string session, bool allowed,
                                  Func<Dictionary<string, object>, Request, object> pair = null)
        {
            this.owner = owner;
            this.pair = pair;
            this.session = session;
            this.allowed = allowed;
            listener = new NamedPipeServerStream(Name, PipeDirection.InOut, 1, PipeTransmissionMode.Byte,
                                                 PipeOptions.Asynchronous);
            thread = new Thread(Run) { IsBackground = true, Name = "Computer Use held worker port" };
            thread.Start();
        }
        internal void Grant(long id, Request request)
        {
            lock (gate) { grantedId = id; grantedRequest = request; }
        }
        internal void Revoke() { lock (gate) grantedRequest = null; }
        Request ResolveRequest(long id, int timeout)
        {
            lock (gate)
            {
                if (grantedRequest == null || id != grantedId)
                    throw new Failure("stale_target", "held command no longer belongs to an active native request");
                grantedRequest.Check();
                return new Request(grantedRequest.Token, Math.Max(1, Math.Min(timeout,
                    (int)(grantedRequest.Deadline - Wire.Now))), allowed);
            }
        }
        bool StopOwner()
        {
            try { owner.Stop("operation_failed"); return true; }
            catch (Exception error)
            {
                // A cleanup timeout is evidence, not an unhandled exception
                // allowed to terminate the entire .NET Framework driver.
                Console.Error.WriteLine("Held input cleanup unconfirmed: " + error.Message);
                lock (gate) { closed = true; if (listener != null) listener.Dispose(); }
                return false;
            }
        }
        void RetireBridge(Exception error)
        {
            // A failed pipe reset cannot be reused or escape the background
            // thread. Preserve cleanup uncertainty while retiring this port.
            try { StopOwner(); }
            catch (Exception cleanup) { Console.Error.WriteLine("Held input cleanup unconfirmed: " + cleanup.Message); }
            lock (gate)
            {
                closed = true;
                try { if (listener != null) listener.Dispose(); }
                catch (IOException cleanup) { Console.Error.WriteLine("Held pipe close failed: " + cleanup.Message); }
            }
            Console.Error.WriteLine("Held input bridge retired: " + error.Message);
        }
        void Run()
        {
            var pipe = listener;
            while (true)
            {
                lock (gate) if (closed) return;
                bool connected = false, inputCommand = false;
                try
                {
                    // On Windows, disposing a synchronous listener does not
                    // wake ConnectNamedPipe. Do not delay returning an input
                    // lease behind the join timeout of this unrelated port.
                    pipe.WaitForConnectionAsync(stopping.Token).GetAwaiter().GetResult();
                    connected = true;
                    var reader = new StreamReader(pipe, new UTF8Encoding(false), false, 1024, true);
                    var writer = new StreamWriter(pipe, new UTF8Encoding(false), 1024, true) { AutoFlush = true };
                    object response;
                    try
                    {
                        var raw = reader.ReadLine();
                        if (raw == null) throw new IOException("held worker disconnected");
                        var value = Wire.Object(Wire.Serializer().DeserializeObject(raw));
                        Wire.Keys(value, "session,request,method,parameters,timeoutMs");
                        if (Wire.Str(value, "session") != session) throw new Failure("invalid_request", "held input session differs");
                        var request = ResolveRequest((long)Wire.Num(value, "request", 0, 9007199254740991, true),
                            (int)Wire.Num(value, "timeoutMs", 1, 120000, true));
                        string method = Wire.Str(value, "method");
                        var p = Wire.Object(value["parameters"]);
                        object result;
                        if (method == "state") result = owner.State(p, request);
                        else if (method == "pair" && pair != null)
                            result = pair(p, request);
                        else if (method == "admit")
                        {
                            Wire.Keys(p, "kind,parameters,global", "target");
                            result = owner.Admit(Wire.Str(p, "kind"), Wire.Object(p["parameters"]), Wire.Bool(p, "global"),
                                                 request, p.ContainsKey("target") ? Wire.Object(p["target"]) : null);
                        }
                        else if (method == "execute")
                        {
                            Wire.Keys(p, "kind,parameters,target");
                            inputCommand = true;
                            result = owner.Execute(Wire.Str(p, "kind"), Wire.Object(p["parameters"]), Wire.Object(p["target"]), request);
                        }
                        else if (method == "executeApp")
                        {
                            Wire.Keys(p, "kind,parameters,target,endpoint");
                            inputCommand = true;
                            result = owner.ExecuteApp(Wire.Str(p, "kind"), Wire.Object(p["parameters"]),
                                Wire.Object(p["target"]), p["endpoint"] == null ? null : Wire.Object(p["endpoint"]), request);
                        }
                        else throw new Failure("invalid_request", "unknown private held input method");
                        response = Wire.Obj("result", result);
                    }
                    catch (Exception error)
                    {
                        var failure = error as Failure;
                        response = Wire.Obj("error", Wire.Obj("code", failure == null ? "execution_unknown" : failure.Code,
                            "detail", error.Message, "takeover", error is InputTakenOver, "notSent", error is DirectedNotSent,
                            "pointPosted", error is DirectedNotSent ? ((DirectedNotSent)error).PointPosted : null));
                    }
                    writer.WriteLine(Wire.Json(response));
                }
                // A lost query/admission reply owns no input to unwind. Parent
                // cancellation and worker retirement still stop the owner.
                catch (IOException) { if (inputCommand && !StopOwner()) return; }
                catch (ObjectDisposedException) { return; }
                catch (Exception error)
                {
                    lock (gate) if (closed) return;
                    StopOwner();
                    Console.Error.WriteLine("Held input bridge stopped: " + error.Message);
                    return;
                }
                finally
                {
                    // A broken accepted connection may already report false
                    // from IsConnected; it still needs Disconnect before reuse.
                    try { if (connected) pipe.Disconnect(); }
                    catch (ObjectDisposedException) { }
                    catch (IOException error) { RetireBridge(error); }
                }
            }
        }
        public void Dispose()
        {
            lock (gate)
            {
                if (stopping.IsCancellationRequested) return;
                closed = true;
                stopping.Cancel();
                if (listener != null) listener.Dispose();
            }
            if (thread.Join(1000)) stopping.Dispose();
        }
    }

    internal sealed class NativeDragProxy : INativeAppHeldDrag
    {
        readonly string pipe, session;
        internal NativeDragProxy(string pipe, string session) { this.pipe = pipe; this.session = session; }
        object Call(string method, Dictionary<string, object> parameters, Request request)
        {
            bool submitted = false;
            try { return CallCore(method, parameters, request, ref submitted); }
            catch (IOException error) { throw TransportFailure(submitted, request, error); }
            catch (ObjectDisposedException error) { throw TransportFailure(submitted, request, error); }
            catch (TimeoutException error) { throw TransportFailure(submitted, request, error); }
        }
        static Failure TransportFailure(bool submitted, Request request, Exception error)
        {
            if (submitted)
                return new Failure("execution_unknown",
                    "held input owner did not acknowledge: " + error.Message + "; do not replay input",
                    "reconnect and observe; do not replay the original input");
            request.Check();
            return new Failure("input_unavailable",
                "held input owner unavailable before command submission: " + error.Message);
        }
        object CallCore(string method, Dictionary<string, object> parameters, Request request, ref bool submitted)
        {
            request.Check();
            using (var connection = new NamedPipeClientStream(".", pipe, PipeDirection.InOut))
            using (var interrupted = new CancellationTokenSource())
            {
                interrupted.CancelAfter(Math.Max(1, (int)(request.Deadline - Wire.Now) + 750));
                using (request.Token.Register(() => interrupted.CancelAfter(750)))
                using (interrupted.Token.Register(() => connection.Dispose()))
                {
                connection.Connect(Math.Max(1, Math.Min(2000, (int)(request.Deadline - Wire.Now))));
                var writer = new StreamWriter(connection, new UTF8Encoding(false)) { AutoFlush = true };
                var reader = new StreamReader(connection, new UTF8Encoding(false));
                string frame = Wire.Json(Wire.Obj("session", session, "request", request.NativeRequestId,
                    "method", method, "parameters", parameters,
                    "timeoutMs", Math.Max(1, Math.Min(120000, (int)(request.Deadline - Wire.Now)))));
                request.Check();
                submitted = true; // A failed write may have delivered a request prefix.
                if (method == "execute" || method == "executeApp") request.Effect = true;
                writer.WriteLine(frame);
                string line = reader.ReadLine();
                if (line == null) throw new Failure("execution_unknown", "held input owner disconnected; do not replay input");
                var response = Wire.Object(Wire.Serializer().DeserializeObject(line));
                object raw;
                if (response.TryGetValue("error", out raw))
                {
                    var error = Wire.Object(raw);
                    if (error.ContainsKey("takeover") && Wire.Bool(error, "takeover")) throw new InputTakenOver();
                    if (error.ContainsKey("notSent") && Wire.Bool(error, "notSent"))
                        throw DirectedNotSent.FromWire(error);
                    throw new Failure(Wire.Str(error, "code"), Wire.Str(error, "detail"));
                }
                return response["result"];
                }
            }
        }
        internal object Pair(Dictionary<string, object> parameters, Request request)
        {
            return Call("pair", parameters, request);
        }
        public bool Admit(string kind, Dictionary<string, object> parameters, bool global, Request request,
                          Dictionary<string, object> target = null)
        {
            var args = Wire.Obj("kind", kind, "parameters", parameters, "global", global);
            if (target != null) args["target"] = target;
            return (bool)Call("admit", args, request);
        }
        public object Execute(string kind, Dictionary<string, object> parameters, Dictionary<string, object> target, Request request)
        {
            bool priorEffect = request.Effect;
            var result = Wire.Object(Call("execute", Wire.Obj("kind", kind, "parameters", parameters, "target", target), request));
            if (Equals(result["dispatch"], "notDispatched")) request.Effect = priorEffect;
            return result;
        }
        public object ExecuteApp(string kind, Dictionary<string, object> parameters,
            Dictionary<string, object> target, Dictionary<string, object> endpoint, Request request)
        {
            bool priorEffect = request.Effect;
            var result = Wire.Object(Call("executeApp", Wire.Obj("kind", kind, "parameters", parameters,
                "target", target, "endpoint", endpoint), request));
            if (Equals(result["dispatch"], "notDispatched")) request.Effect = priorEffect;
            return result;
        }
        public object State(Dictionary<string, object> parameters, Request request) { return Call("state", parameters, request); }
    }
}
