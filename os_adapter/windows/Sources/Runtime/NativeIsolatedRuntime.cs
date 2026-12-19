// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;

namespace ComputerUse.Windows
{
    // Public request journaling lives in Driver. A replaceable worker owns all
    // UIA objects. Verified Win32 window identities and immutable capture maps
    // survive a read timeout. UIA elements, text and operations do not.
    internal sealed class NativeIsolatedRuntime : INativeRuntime, INativeWorkerHealthStatus
    {
        readonly string session;
        readonly WindowPreview preview = new WindowPreview();
        readonly object windowGate = new object();
        internal void ConfigurePreview(object raw)
        {
            var command = raw as Dictionary<string, object>;
            Dictionary<string, object> entry = null;
            long generation = 0;
            object scope;
            if (command != null && command.TryGetValue("surface", out scope) && scope is string)
            {
                // A read or input may run concurrently. Use the exact retained
                // checkpoint, even if an auxiliary query just visited another HWND.
                lock (windowGate)
                    if (windows.TryGetValue((string)scope, out entry))
                        generation = generations[(string)scope];
            }
            preview.Configure(raw, entry, generation);
        }
        void ForgetWindow(string id)
        {
            lock (windowGate)
            {
                windows.Remove(id);
                generations.Remove(id);
            }
        }

        readonly bool globalInputAllowed;
        readonly NativeDragSession heldDrag;
        readonly NativeDragBridge heldBridge;
        readonly DirectedInputChannel pairs = new DirectedInputChannel();
        readonly AgentPointer pointer = new AgentPointer();
        NativeObservationFrames frames;
        INativeWorkerProcess child;
        readonly Func<INativeWorkerProcess> createChild;
        public string WorkerRetirementReason { get; private set; }
        internal bool WorkerExitConfirmed { get; private set; }
        internal string WorkerDisposalFailure { get; private set; }
        string retiredOperation;
        string retiredCleanup;
        readonly Dictionary<string, Dictionary<string, object>> windows =
            new Dictionary<string, Dictionary<string, object>>();
        readonly Dictionary<string, long> generations = new Dictionary<string, long>();
        readonly NativePointerCaptures captures = new NativePointerCaptures();
        readonly HashSet<string> completedReads = new HashSet<string>();
        readonly Queue<string> completedOrder = new Queue<string>();
        string operation;
        NativeDesktopImpact impact, pendingImpact;
        string pendingOperation;
        bool writing, retired, recycleRequested, recycleAfterSuccess;
        string pasteSurface;
        double readDeadline;
        long sequence;
        string[] capabilities;
        public string[] Capabilities
        {
            get {
                return capabilities.Concat(new[] { "nativeReadIsolation", "nativeWindowReadiness", "nativeWindowPreviewV1",
                                                   "nativePostwriteForegroundReturn", "nativeDeferredInputGuardV1",
                                                   "nativeRetainedInputScopeV1", "nativeVisualResponseV1",
                                                   "nativeObservationDeltaV1" }).ToArray();
            }
        }
        internal NativeIsolatedRuntime(string session, bool globalInputAllowed, Func<INativeWorkerProcess> createChild = null)
        {
            this.session = session;
            this.globalInputAllowed = globalInputAllowed;
            heldDrag = new NativeDragSession(() => new NativeDragInputWin32(globalInputAllowed),
                CreateAppDragInput, IndependentWindows);
            heldBridge = new NativeDragBridge(heldDrag, session, globalInputAllowed, SendPair);
            this.createChild = createChild ?? (() => new NativeChildProcess("--native-worker"));
            try
            {
                Start(new Request(CancellationToken.None, 8000));
            }
            catch
            {
                heldBridge.Dispose();
                heldDrag.Dispose();
                pointer.Dispose();
                throw;
            }
        }

        object SendPair(Dictionary<string, object> parameters, Request request)
        {
            var command = Wire.Object(parameters["command"]);
            var op = Wire.Str(command, "op");
            if (op == "protectClipboard" || op == "confirmClipboard")
            {
                var worker = child as NativeChildProcess;
                var owner = new IntPtr(Int64.Parse(Wire.Str(command, "owner")));
                if (pasteSurface == null || !writing || worker == null || worker.Exited ||
                    Native.PID(owner) != worker.ProcessId)
                    throw new Failure("input_unavailable", "clipboard publisher no longer belongs to this paste");
                if (op == "protectClipboard")
                {
                    var consumer = DirectedPair.Bind(Wire.Object(command["source"]));
                    lock (windowGate)
                    {
                        Dictionary<string, object> record;
                        if (!windows.TryGetValue(pasteSurface, out record) || !Valid(record, generations[pasteSurface]) ||
                            !Native.Inside(new IntPtr(Convert.ToInt64(record["handle"])), consumer.Handle))
                            throw new Failure("stale_target", "paste receiver left its original window");
                    }
                }
            }
            if (op == "endClipboard") throw new Failure("invalid_request", "clipboard cleanup belongs to the driver");
            if (op == "reserve")
            {
                Wire.Keys(parameters, "command,timeout,surface");
                string surface = Wire.Str(parameters, "surface");
                string kind = Wire.Str(command, "kind");
                if ((kind == "documentPaste" || kind == "pasteKey") && (!writing || pasteSurface != surface))
                    throw new Failure("invalid_request", "document paste requires the original clipboard target");
                if (Wire.Str(command, "kind") == "drag")
                    throw new Failure("invalid_request", "persistent input belongs to the held owner");
                var root = Wire.Object(command["root"]);
                lock (windowGate)
                {
                    Dictionary<string, object> record;
                    if (!windows.TryGetValue(surface, out record) || !Valid(record, generations[surface]) ||
                        Convert.ToInt64(record["handle"]).ToString() != Wire.Str(root, "handle") ||
                        Convert.ToUInt32(record["pid"]) != Convert.ToUInt32(root["pid"]) ||
                        !Equals(record["started"], root["started"]))
                        throw new Failure("stale_target", "directed pair lost its original parent checkpoint");
                }
                parameters.Remove("surface");
            }
            return pairs.Call(parameters, request);
        }

        bool IndependentWindows(Dictionary<string, object> pressed, Dictionary<string, object> next)
        {
            string first = Wire.Str(pressed, "surface"), second = Wire.Str(next, "surface");
            if (first == second || !Equals(pressed["session"], next["session"])) return false;
            lock (windowGate)
            {
                Dictionary<string, object> a, b;
                return windows.TryGetValue(first, out a) && windows.TryGetValue(second, out b) &&
                       Convert.ToUInt32(a["pid"]) != Convert.ToUInt32(b["pid"]) &&
                       Valid(a, generations[first]) && Valid(b, generations[second]);
            }
        }

        INativeDragInput CreateAppDragInput(Dictionary<string, object> endpoint, Request request)
        {
            request.Check();
            // The parent checkpoint owns HWND generation across worker restarts.
            // A worker-local generation count is never transplanted across processes.
            lock (windowGate)
            {
                Dictionary<string, object> retained;
                string surface = Wire.Str(endpoint, "surface");
                if (!windows.TryGetValue(surface, out retained) ||
                    Convert.ToInt64(retained["handle"]).ToString() != Wire.Str(endpoint, "window") ||
                    Convert.ToUInt32(retained["pid"]) != Convert.ToUInt32(endpoint["pid"]) ||
                    !Equals(retained["started"], endpoint["started"]))
                    throw new Failure("stale_target", "directed drag window no longer matches its retained parent checkpoint");
                var identity = new Dictionary<string, object>(endpoint);
                identity["generation"] = generations[surface].ToString();
                return new NativeAppDragInputWin32(identity, request, pairs.Call);
            }
        }

        bool Valid(Dictionary<string, object> item, long generation)
        {
            try
            {
                new Window { Handle = new IntPtr(Convert.ToInt64(item["handle"])), Pid = Convert.ToUInt32(item["pid"]),
                             Started = Int64.Parse((string)item["started"]), Generation = generation }
                    .Validate();
                return true;
            }
            catch
            {
                return false;
            }
        }

        void Start(Request request)
        {
            if (retired)
                throw new Failure("execution_unknown", "native worker is retired; reconnect before further operations");
            if (child != null)
                return;
            foreach (string id in windows.Keys.ToArray())
                if (!Valid(windows[id], generations[id]))
                {
                    ForgetWindow(id);
                }
            child = createChild();
            sequence = 0;
            frames = new NativeObservationFrames();
            try
            {
                child.Send(Wire.Obj("session", session, "heldPipe", heldBridge.Name, "windows", windows.Values.ToArray(),
                                    "captures", captures.Checkpoints(CaptureScopeRetained)));
                var ready = Receive(request, Wire.Now + 5000);
                if (!ready.ContainsKey("ready") || !Equals(ready["ready"], true))
                    throw new InvalidOperationException("native worker bootstrap failed");
                child.Send(Wire.Obj("version", 6, "id", 0, "method", "hello", "params", Wire.Obj("globalInputAllowed", globalInputAllowed)));
                var hello = Receive(request, Wire.Now + 5000);
                var result = Wire.Object(hello["result"]);
                if (!Equals(result["globalInputAllowed"], globalInputAllowed))
                    throw new Failure("invalid_request", "native worker input permission differs from this session");
                capabilities = Wire.Array(result["capabilities"]).Cast<string>().ToArray();
            }
            catch
            {
                RetireWorker();
                throw;
            }
        }

        bool CaptureScopeRetained(NativePointerCapture capture)
        {
            var binding = capture.Binding;
            string surface = binding["surface"] as string;
            return surface == null || windows.ContainsKey(surface) && windows.Values.Any(
                item => Equals(item["window"], binding["rootWindow"]) && Equals(item["instance"], binding["instance"]));
        }

        void CheckpointCapture(object raw, Dictionary<string, object> parameters, object result)
        {
            var captured = Wire.Object(result);
            var capture = NativePointerCapture.Restore(raw, session);
            string id = Equals(captured["kind"], "desktopCapture") ? (string)captured["desktopRef"]
                        : (string)Wire.Object(captured["image"])["id"];
            var expected = NativeBinding.Resolve(parameters["target"], session);
            expected["capture"] = id;
            if (!NativeWriteOperation.Same(capture.Binding, expected))
                throw new Failure("invalid_request", "capture checkpoint does not match the delivered image");
            captures.Retain(capture);
        }

        Dictionary<string, object> Receive(Request request, double limit)
        {
            while (true)
            {
                request.Check();
                if (Wire.Now >= limit)
                    throw new Failure("observation_unavailable",
                                      "native provider did not return within the isolated read budget");
                string line = child.Poll(20);
                if (line != null)
                {
                    var value = Wire.Object(Wire.Serializer().DeserializeObject(line));
                    if (value.ContainsKey("visualPointer"))
                    {
                        try
                        {
                            pointer.Notice(value["visualPointer"]);
                        }
                        catch
                        {
                        }

                        continue;
                    }

                    return value;
                }
            }
        }

        void CancelChild(long id)
        {
            try { child.Send(Wire.Obj("version", 6, "session", session, "cancel", id)); }
            catch { }
        }

        void Checkpoint(object raw, Dictionary<IntPtr, long> before)
        {
            foreach (object value in Wire.Array(raw))
            {
                var item = Wire.Object(value);
                string id = (string)item["surface"];
                var handle = new IntPtr(Convert.ToInt64(item["handle"]));
                long generation;
                if (!generations.TryGetValue(id, out generation) && !before.TryGetValue(handle, out generation))
                    generation = 0;
                // A destroy during this request is ambiguous even if the HWND
                // has since been reused. Never import it into a fresh worker.
                if (!Valid(item, generation))
                {
                    ForgetWindow(id);
                    continue;
                }

                lock (windowGate)
                {
                    windows[id] = item;
                    generations[id] = generation;
                }
            }
        }
        bool StopOwnedWorker(int grace = 0)
        {
            if (child == null)
                return WorkerExitConfirmed;
            bool confirmed = false;
            try
            {
                confirmed = child.Stop(grace) && child.ExitConfirmed;
            }
            catch
            {
            }
            if (!confirmed)
                return false;
            WorkerExitConfirmed = true;
            var stopped = child;
            child = null;
            // Process exit is proven; disposal cannot erase the original receipt
            // or upgrade the operation's failed preparation-cleanup evidence.
            try
            {
                stopped.Dispose();
            }
            catch (Exception error)
            {
                WorkerDisposalFailure = error.GetType().Name + ": " + error.Message;
                retired = true;
            }
            return true;
        }
        void RetireWorker(bool completedRead = false)
        {
            // Acknowledged read recycling replaces only the UIA process. A
            // directed press belongs to the stable driver and its live sender.
            // Disconnects, failed reads and unconfirmed retirement still cancel.
            var worker = child as NativeChildProcess;
            bool preserve = completedRead && !writing && !retired && pairs.HasHeldPair &&
                            worker != null && !worker.Exited && !pairs.OwnerExited();
            StopMenu();
            if (!preserve) StopHeldDrag("operation_failed");
            if (child == null) return;
            bool stopped = StopOwnedWorker();
            if (preserve && (!stopped || WorkerDisposalFailure != null)) StopHeldDrag("operation_failed");
            if (!stopped)
            {
                retired = true;
                throw new Failure("execution_unknown", "isolated native worker termination was not confirmed");
            }
            if (WorkerDisposalFailure != null)
                throw new Failure("execution_unknown",
                                  "isolated native worker exited, but process-resource cleanup failed");
        }
        void RetireUnsafeWorker(string reason, Dictionary<string, object> response)
        {
            StopMenu();
            StopHeldDrag("operation_failed");
            // Sticky before Stop: exceptions/false results never reopen this session.
            retired = true;
            if (WorkerRetirementReason == null)
                WorkerRetirementReason = reason;
            retiredOperation = operation;
            retiredCleanup = "failed";
            bool stopped = StopOwnedWorker();
            try
            {
                pointer.End(false);
            }
            catch
            {
            }
            object raw;
            if (response.TryGetValue("result", out raw))
            {
                var receipt = Wire.Object(raw);
                // Retain original dispatch, preparation and error evidence. A
                // poisoned success must still fail closed through existing fields.
                if (receipt.ContainsKey("cleanup"))
                    receipt["cleanup"] = "failed";
                if (receipt.ContainsKey("retryReason"))
                    receipt["retryReason"] = null;
                if (receipt.ContainsKey("errorCode") && receipt["errorCode"] == null)
                    receipt["errorCode"] = "execution_unknown";
                if (!stopped && receipt.ContainsKey("detail"))
                    receipt["detail"] = (string)receipt["detail"] +
                                        " Native worker termination was not confirmed; reconnect before further input.";
            }
            else if (!stopped && response.TryGetValue("error", out raw))
            {
                var error = Wire.Object(raw);
                error["detail"] = (string)error["detail"] + " Native worker termination was not confirmed.";
                error["next"] = "reconnect and observe; do not replay the original input";
            }
        }

        void RetireReadWorker(Request finish = null)
        {
            // Never acknowledge cleanup before the old process is confirmed
            // gone. Failure leaves this session retired, not safely resumable.
            RetireWorker(finish != null && recycleAfterSuccess && !finish.Token.IsCancellationRequested &&
                         Wire.Now < Math.Min(finish.Deadline, readDeadline));
            if (operation != null)
            {
                completedReads.Add(operation);
                completedOrder.Enqueue(operation);
                operation = null;
                while (completedOrder.Count > 64)
                    completedReads.Remove(completedOrder.Dequeue());
            }

            recycleRequested = recycleAfterSuccess = false;
        }

        NativeDesktopImpact StartImpact(Dictionary<string, object> parameters)
        {
            if (!Equals(parameters["mode"], "write")) return null;
            var binding = Wire.Object(parameters["target"]);
            var handle = IntPtr.Zero;
            object scope;
            if (binding.TryGetValue("surface", out scope) && scope is string)
            {
                Dictionary<string, object> value;
                lock (windowGate)
                    if (windows.TryGetValue((string)scope, out value))
                        handle = new IntPtr(Convert.ToInt64(value["handle"]));
            }
            return new NativeDesktopImpact(handle, Wire.Str(Wire.Object(parameters["intent"]), "kind"),
                                           scope is string && parameters.ContainsKey("dispatchEvidence"),
                                           parameters.ContainsKey("dispatchEvidence"));
        }

        object PerformObserved(string method, Dictionary<string, object> parameters, Request request)
        {
            if (method == "finishForegroundReturn")
            {
                Wire.Keys(parameters, "operation");
                if (pendingImpact == null || Wire.Str(parameters, "operation") != pendingOperation)
                    throw new Failure("stale_target", "the foreground observation belongs to another write");
                var completed = pendingImpact;
                pendingImpact = null;
                pendingOperation = null;
                return completed.Finish(request);
            }

            var started = method == "begin" ? StartImpact(parameters) : null;
            bool finish = method == "finish" && Wire.Str(parameters, "operation") == operation;
            bool retain = finish && parameters.ContainsKey("afterObservation") && Wire.Bool(parameters, "afterObservation");
            if (retain)
            {
                Wire.Keys(parameters, "operation,afterObservation");
                parameters = Wire.Obj("operation", operation);
            }
            bool observeInput = method == "execute" || method == "reopenApplication";
            if (observeInput && impact != null) impact.BeforeExecute();
            var result = PerformCore(method, parameters, request);
            if (method == "begin") impact = started;
            if (observeInput && impact != null) impact.Record(Wire.Object(result));
            if (finish)
            {
                if (retain && impact != null && impact.Executed && Equals(Wire.Object(result)["cleanup"], "complete"))
                {
                    pendingImpact = impact;
                    pendingOperation = Wire.Str(parameters, "operation");
                    Wire.Object(result)["foregroundPending"] = true;
                }
                impact = null;
            }
            return result;
        }

        public object Perform(string method, Dictionary<string, object> parameters, Request request)
        {
            if (method == "dragState") return heldDrag.State(parameters, request);
            if (method == "begin" && pairs.MenuOpen && Equals(parameters["mode"], "write"))
            {
                var intent = Wire.Str(Wire.Object(parameters["intent"]), "kind");
                var target = Wire.Object(parameters["target"]);
                bool appKey = intent == "key" && target.ContainsKey("node") && target["node"] == null;
                if (NativeBinding.IsGlobal(target) || !appKey && intent != "click" && intent != "openMenu")
                    pairs.EndMenu();
            }
            using (request.Token.Register(() => StopHeldDrag("cancelled")))
            using (var isolation = method == "capture" ? pointer.IsolateCapture() : null)
            {
                try
                {
                    return PerformObserved(method, parameters, request);
                }
                catch
                {
                    try
                    {
                        if (writing || method == "begin")
                            pointer.Outcome(false);
                        if (retired || child == null)
                            pointer.End(false);
                    }
                    catch
                    {
                    }

                    throw;
                }
                finally
                {
                    heldBridge.Revoke();
                    try
                    {
                        pairs.EndRequest();
                        if (method == "finish" || method == "begin" && operation == null || retired)
                            heldDrag.EndCompanion();
                    }
                    catch (Exception error)
                    {
                        retired = true;
                        WorkerRetirementReason = "directed cleanup was not confirmed: " + error.Message;
                        retiredOperation = operation;
                        retiredCleanup = "unknown";
                    }
                }
            }
        }

        object PerformCore(string method, Dictionary<string, object> parameters, Request request)
        {
            if (method == "finish" && retiredOperation != null && Wire.Str(parameters, "operation") == retiredOperation)
                return Wire.Obj("cleanup", retiredCleanup);
            if (method == "finish" && completedReads.Contains(Wire.Str(parameters, "operation")))
                return Wire.Obj("cleanup", "complete");
            if (recycleRequested)
            {
                if (method == "finish" && Wire.Str(parameters, "operation") == operation)
                {
                    RetireReadWorker(request);
                    return Wire.Obj("cleanup", "complete");
                }

                // A directory stage may request applications then surfaces in
                // one read lease. Drain only their Win32 metadata; the Python
                // caller finishes this lease before reading trees or pixels.
                var query = method == "inspect" ? Wire.Object(parameters["query"]) : null;
                if (query == null || !new[] { "applications", "surfaces", "windowCatalogue" }.Contains(Wire.Str(query, "kind")))
                    throw new Failure(
                        "stale_target",
                        "UIA enrichment failed during this read lease");
            }

            Start(request);
            bool writeRequest = writing || method == "begin" && Equals(parameters["mode"], "write");
            if (method == "prepareObservation" || method == "reopenApplication")
                request.Effect = true; // Lost reply may hide a foreground change, never a content dispatch.
            long id = ++sequence;
            var forwarded = parameters;
            long? workerBase = frames.Prepare(method, ref forwarded);
            var before = Native.GenerationSnapshot();
            heldBridge.Grant(id, request);
            child.Send(Wire.Obj("version", 6, "session", session, "id", id, "method", method, "params", forwarded,
                                "timeoutMs", Math.Max(1, Math.Min(120000, (int)(request.Deadline - Wire.Now)))));
            Dictionary<string, object> response;
            int cleanupGraceMs = 750;
            try
            {
                // Input retains its own deadline/cleanup contract. This limit
                // applies only to observations and never replays a command.
                try
                {
                    response = Receive(request, writeRequest ? request.Deadline
                                                             : Math.Min(request.Deadline, Wire.Now + Request.IsolatedReadMs));
                }
                catch (Failure interrupted)
                {
                    if (!writeRequest || method != "execute" ||
                        (interrupted.Code != "cancelled" && interrupted.Code != "deadline_exceeded")) throw;
                    // The worker owns dispatch and paired cleanup. Collect its terminal receipt
                    // using the existing cleanup allowance; never grant it another action budget.
                    CancelChild(id);
                    var cleanup = new Request(CancellationToken.None, cleanupGraceMs);
                    cleanupGraceMs = 0;
                    response = Receive(cleanup, cleanup.Deadline);
                    if (Convert.ToInt64(response["id"]) != id || !Equals(response["session"], session))
                        throw new Failure("execution_unknown", "the interrupted write returned a different request");
                    // The child may see our cancellation frame before its own local timer.
                    // Preserve the original public reason and all of its observed input progress.
                    if (interrupted.Code == "deadline_exceeded")
                    {
                        object rawReply;
                        bool stepResult = response.TryGetValue("result", out rawReply);
                        if (stepResult || response.TryGetValue("error", out rawReply))
                        {
                            var reply = Wire.Object(rawReply);
                            string key = stepResult ? "errorCode" : "code";
                            object reason;
                            if (reply.TryGetValue(key, out reason) && Equals(reason, "cancelled"))
                            {
                                reply[key] = interrupted.Code;
                                reply["detail"] = "Request deadline expired. " + reply["detail"];
                            }
                        }
                    }
                }
            }
            catch (Exception error)
            {
                if (writeRequest)
                {
                    request.Effect = method == "execute" || method == "reopenApplication";
                    CancelChild(id);

                    // Let native units release paired keys before terminating.
                    retired = true;
                    if (WorkerRetirementReason == null)
                        WorkerRetirementReason = "native write worker did not return";
                    retiredOperation = operation;
                    retiredCleanup = "unknown";
                    StopHeldDrag("operation_failed");
                    bool stopped = StopOwnedWorker(cleanupGraceMs);
                    throw new Failure(
                        "execution_unknown",
                        "native write worker stopped responding; no command was replayed; reconnect and observe" +
                            (stopped ? "" : "; worker termination was not confirmed"));
                }

                RetireReadWorker();
                var failure = error as Failure;
                if (failure != null && (failure.Code == "cancelled" || failure.Code == "deadline_exceeded"))
                    throw;
                throw new Failure(
                    "observation_unavailable",
                    "read worker was stopped after a blocked or failed provider call; the selected window is retained, old element and text references require a fresh read. " +
                        error.Message);
            }

            if (Convert.ToInt64(response["id"]) != id || !Equals(response["session"], session))
            {
                RetireWorker();
                throw new Failure("observation_unavailable", "native worker response identity mismatch");
            }
            object delivered;
            if (response.TryGetValue("globalEvents", out delivered))
                Interlocked.Add(ref Native.GlobalEvents, Convert.ToInt64(delivered));
            object retirement;
            if (response.TryGetValue("workerRetirement", out retirement))
            {
                string reason = "invalid native worker retirement evidence";
                try
                {
                    var health = Wire.Object(retirement);
                    Wire.Keys(health, "reason,cleanup");
                    if (Wire.Str(health, "cleanup") == "failed")
                        reason = Wire.Str(health, "reason");
                }
                catch
                {
                }
                // Even malformed health evidence invalidates the worker; do not
                // parse a checkpoint or run another request to investigate it.
                RetireUnsafeWorker(reason, response);
            }
            else
            {
                Checkpoint(response["windowCheckpoint"], before);
                try
                {
                    pointer.Checkpoint(windows, generations);
                    if (response.ContainsKey("pointerCheckpoint"))
                        pointer.Notice(response["pointerCheckpoint"]);
                }
                catch
                {
                }
                if (response.ContainsKey("recycleReadWorker") && Equals(response["recycleReadWorker"], true))
                {
                    if (writeRequest)
                    {
                        retired = true;
                        RetireWorker();
                        throw new Failure("execution_unknown",
                                          "native write worker unexpectedly requested read recovery");
                    }
                    recycleRequested = true;
                    recycleAfterSuccess = false;
                }
            }

            object raw;
            if (response.TryGetValue("error", out raw))
            {
                var error = Wire.Object(raw);
                request.Effect = !Equals(error["effect"], "none");
                if (method == "inspect" && error.ContainsKey("target") && Equals(error["target"], "observationNode"))
                    request.Target = "observationNode";
                throw new Failure((string)error["code"], (string)error["detail"], (string)error["next"]);
            }

            var result = response["result"];
            var observation = workerBase.HasValue
                ? frames.Accept(Wire.Object(result), id, request.NativeRequestId, workerBase.Value)
                : null;
            if (method == "reopenApplication")
                request.Effect = Equals(Wire.Object(result)["dispatch"], "dispatched");
            if (!retired && method == "capture" && response.TryGetValue("captureCheckpoint", out raw) && raw != null)
                CheckpointCapture(raw, parameters, result);
            if (method == "prepareObservation")
            {
                var receipt = Wire.Object(result);
                request.Effect = !Equals(receipt["activation"], "notRequested") ||
                                 Equals(receipt["raiseStatus"], "requested") || Equals(receipt["raiseStatus"], "unknown");
            }
            if (method == "begin")
            {
                operation = (string)Wire.Object(result)["operation"];
                writing = Equals(parameters["mode"], "write");
                pasteSurface = writing && !NativeBinding.IsGlobal(Wire.Object(parameters["target"])) &&
                               Equals(Wire.Object(parameters["intent"])["kind"], "paste")
                    ? Wire.Object(parameters["target"])["surface"] as string : null;
                readDeadline = request.Deadline;
                if (writing && !NativeBinding.IsInstallation(Wire.Object(parameters["target"])))
                    try
                    {
                        pointer.Begin(operation, Wire.Object(parameters["target"]), Wire.Object(parameters["intent"]));
                    }
                    catch
                    {
                    }
            }
            if (!retired && (method == "inspect" || method == "capture"))
                try
                {
                    pointer.Observe(method, parameters, result);
                }
                catch
                {
                }

            // Set only after the read result and its checkpoints were accepted.
            if (recycleRequested) recycleAfterSuccess = true;
            if (method == "finish")
            {
                pointer.End();
                if (recycleRequested)
                    RetireReadWorker(Equals(Wire.Object(result)["cleanup"], "complete") ? request : null);
                operation = null;
                writing = false;
            }

            if (method == "execute" && Wire.Object(result)["errorCode"] != null)
                pointer.Outcome(false);
            return observation ?? result;
        }

        public void Expire()
        {
            if (retired)
                return;
            // A held App gesture outlives the RPC. Neither an idle worker
            // death nor loss of its independent sender will produce another
            // request token to cancel. Check liveness on the existing pump.
            if (pairs.MenuOpen)
            {
                var worker = child as NativeChildProcess;
                if (worker == null || worker.Exited || pairs.OwnerExited()) StopMenu();
            }
            if (pairs.HasHeldPair)
            {
                var worker = child as NativeChildProcess;
                if (pairs.OwnerExited() || worker != null && worker.Exited)
                    StopHeldDrag("operation_failed");
            }
            if (writing && Wire.Now >= readDeadline)
                pointer.End(false);
            if (recycleRequested && Wire.Now >= readDeadline)
                RetireReadWorker();
        }

        // These calls also run at idle expiry and EOF. Preserve failures
        // for the client without throwing on the protocol reader thread.
        void StopMenu()
        {
            try { pairs.EndMenu(); }
            catch (Exception error)
            {
                retired = true;
                if (WorkerRetirementReason == null)
                    WorkerRetirementReason = "menu cleanup was not confirmed: " + error.Message;
                retiredOperation = operation;
                retiredCleanup = "unknown";
            }
        }

        void StopHeldDrag(string reason)
        {
            try { heldDrag.Stop(reason); }
            catch (Exception error)
            {
                // Cancellation callbacks run on the protocol reader. A timed
                // out cleanup must retire input, never throw off that thread.
                retired = true;
                if (WorkerRetirementReason == null)
                    WorkerRetirementReason = "held input cleanup was not confirmed: " + error.Message;
                retiredOperation = operation;
                retiredCleanup = "unknown";
            }
        }
        internal void StopDisplay()
        {
            StopMenu();
            preview.Configure(null);
            pointer.Dispose();
            StopHeldDrag("connection_closed");
        }

        public void Close()
        {
            StopMenu();
            StopHeldDrag("connection_closed");
            heldBridge.Dispose();
            try { heldDrag.Dispose(); }
            catch (Exception error)
            {
                retired = true;
                WorkerDisposalFailure = "held input owner: " + error.Message;
            }
            pairs.Dispose();
            preview.Configure(null);
            pointer.Dispose();
            if (child != null)
            {
                bool stopped = false;
                try
                {
                    stopped = child.Stop(750) && child.ExitConfirmed;
                }
                catch
                {
                }
                WorkerExitConfirmed = stopped;
                if (!stopped)
                    retired = true;
                // Disposing the owned job is final containment; do not turn it
                // into a claim that the earlier stop or detach was confirmed.
                try
                {
                    child.Dispose();
                }
                catch (Exception error)
                {
                    WorkerDisposalFailure = error.GetType().Name + ": " + error.Message;
                    retired = true;
                }
                finally
                {
                    child = null;
                }
            }
        }
    }
}
