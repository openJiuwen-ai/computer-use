// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    // NativeResourceScope owner across begin/inspect/execute/finish frames.
    // Query/prepare/dispatch subpipelines below borrow this state on the existing
    // single native executor; none independently owns leases or replay history.
    internal sealed class NativeRuntime : INativeRuntime, INativeWorkerHealthStatus
    {
        static readonly string[] ReadCapabilities = { "cancel",
                                                      "requestDedup",
                                                      "nativeOperations",
                                                      "nativeDirectory",
                                                      "nativeWindowCatalogue",
                                                      "nativeForegroundWindowCatalogueV1",
                                                      "nativeWindowTitleSelection",
                                                      "nativeStrictWindowRead",
                                                      "nativeReadMetadataPoolV1",
                                                      "nativePropertyPoolV1",
                                                      "nativeRelations",
                                                      "nativeNodePages",
                                                      "nativeNodeDepthBudget",
                                                      "nativeRelationPages",
                                                      "nativeCapturedText",
                                                      "nativeTableFacts",
                                                      "nativeAdvertisedFields",
                                                      "nativeFollowRelations",
                                                      "nativeUiaReadV2",
                                                      "nativeForegroundUiaV1",
                                                      "nativeUiaTextContext",
                                                      "nativeUiaTextLines",
                                                      "nativeWindowContent",
                                                      "nativeRawNodeMetadata",
                                                      "nativeObservationScopes",
                                                      "nativeReadDiscovery", "nativeApplicationWindowSummary" };

        public string[] Capabilities
        {
            get {
                return ReadCapabilities.Concat(writer == null ? new string[0] : writer.Capabilities)
                    .Concat(reader is INativeReadEventBackend
                        ? new[] { "nativeReadEvents", "nativeReadChangePollV1" } : new string[0])
                    .Concat(reader is INativeReadPreparation ? new[] { "nativeObservationPreparation" } : new string[0])
                    .Concat(capture == null ? new string[0] : new[] { "nativeCapture", "nativeCaptureKinds", "nativeVisualText" })
                    .Concat(new[] { "nativeFrameStreamV1", "nativeDesktopFrameQpcV1", "nativeFrameDisplayV1" })
                    .Concat(launch == null ? new string[0] : new[] { "nativeLaunch", "nativeWindowsApplicationLookup",
                                                                      "nativeBackgroundApplicationReopen" })
                    .ToArray();
            }
        }

        readonly string session;
        readonly Func<object, Dictionary<string, object>> binding;
        readonly INativeReadBackend reader;
        readonly NativeQueryPipeline queries;
        readonly NativeCapturePipeline captures;
        readonly NativeExecution writer;
        readonly Func<Dictionary<string, object>, Func<bool>> observeOwner;
        readonly Action<Dictionary<string, object>, string> noteVisualInput;
        readonly INativeHeldDrag heldDrag;
        readonly FrameStreamHost frames = new FrameStreamHost();
        readonly NativeApplicationLaunch launch;
        readonly INativeCaptureBackend capture;
        readonly Action<string, Dictionary<string, object>, NativePointerPoint, bool, int, bool> displayPointer;
        readonly Dictionary<string, string> finished = new Dictionary<string, string>();
        readonly Queue<string> finishedOrder = new Queue<string>();
        string operation;
        double deadline;
        Dictionary<string, object> original;
        NativeWriteOperation write;
        IDisposable lease;
        bool retired;
        public string WorkerRetirementReason { get; private set; }
        void PromoteWorkerRetirement()
        {
            if (write == null || write.WorkerRetirementReason == null)
                return;
            if (WorkerRetirementReason == null)
                WorkerRetirementReason = write.WorkerRetirementReason;
            retired = true;
        }
        void PreserveRetiredReceipt(Dictionary<string, object> result)
        {
            if (WorkerRetirementReason == null)
                return;
            result["cleanup"] = "failed";
            result["retryReason"] = null;
            if (result["errorCode"] == null)
            {
                result["errorCode"] = "execution_unknown";
                result["detail"] = (string)result["detail"] +
                                   " Native worker preparation cleanup is unconfirmed; reconnect before further input.";
            }
        }
        sealed class Step
        {
            internal Dictionary<string, object> Command;
            internal object Result;
        }

        readonly Dictionary<long, Step> steps = new Dictionary<long, Step>();
        readonly Queue<long> stepOrder = new Queue<long>();
        long highStep;
        internal NativeRuntime(
            string session, INativeReadBackend reader, NativeExecution writer = null,
            INativeCaptureBackend capture = null,
            Action<string, Dictionary<string, object>, NativePointerPoint, bool, int, bool> displayPointer = null,
            NativeApplicationLaunch launch = null, INativeHeldDrag heldDrag = null,
            Func<Dictionary<string, object>, Func<bool>> observeOwner = null,
            Action<Dictionary<string, object>, string> noteVisualInput = null)
        {
            this.session = session;
            this.heldDrag = heldDrag;
            binding = raw => NativeBinding.Resolve(raw, session);
            this.reader = reader;
            this.writer = writer;
            this.observeOwner = observeOwner;
            this.noteVisualInput = noteVisualInput;
            this.launch = launch;
            this.capture = capture;
            var live = capture as NativeCapture;
            if (live != null)
                live.Attach(frames);
            this.displayPointer = displayPointer;
            captures = new NativeCapturePipeline(capture, binding, FinishCurrent, Expire);
            queries = new NativeQueryPipeline(
                reader, raw => NativeBinding.Resolve(raw, session, allowInstallation: launch != null),
                writer == null ? null
                               : new Func<NativeWriteOperation, Dictionary<string, object>, string[], Request, object>(
                                     writer.Inspect),
                FinishCurrent, Expire,
                writer == null ? null
                               : new Func<NativeWriteOperation, Dictionary<string, object>, Request, object>(
                                     writer.InspectCurrentReceiver),
                launch);
        }

        void FinishCurrent()
        {
            if (operation == null)
                return;
            PromoteWorkerRetirement();
            string closed = operation, cleanup = write == null ? "complete" : write.Cleanup;
            var readScope = NativeBinding.IsGlobal(original) || NativeBinding.IsInstallation(original) ? null : reader;
            if (cleanup != "complete")
                retired = true;
            operation = null;
            original = null;
            write = null;
            steps.Clear();
            stepOrder.Clear();
            // Do not enter COM/provider/lease cleanup after unsafe thread state.
            // The outer process owner must confirm exit before accepting more work.
            if (WorkerRetirementReason == null)
                cleanup = NativeResourcePipeline.Release(cleanup, readScope, ref lease, ref retired);
            else
            {
                cleanup = "failed";
                lease = null;
            }
            finished[closed] = cleanup;
            finishedOrder.Enqueue(closed);
            while (finishedOrder.Count > 8)
                finished.Remove(finishedOrder.Dequeue());
        }

        public void Close()
        {
            try
            {
                FinishCurrent();
            }
            finally
            {
                try
                {
                    if (WorkerRetirementReason == null)
                    {
                        var events = reader as INativeReadEventBackend;
                        if (events != null)
                            events.Dispose();
                    }
                }
                finally
                {
                    var disposableCapture = capture as IDisposable;
                    if (disposableCapture != null)
                        disposableCapture.Dispose();
                    frames.Stop();
                }
            }
        }

        public void Expire()
        {
            PromoteWorkerRetirement();
            if (operation != null && (WorkerRetirementReason != null || Wire.Now >= deadline))
                FinishCurrent();
        }

        public object Perform(string method, Dictionary<string, object> p, Request r)
        {
            PromoteWorkerRetirement();
            if (WorkerRetirementReason != null && method != "finish")
                throw new Failure("execution_unknown",
                                  "native worker preparation cleanup is unconfirmed; this runtime is retired");
            try
            {
                return PerformCore(method, p, r);
            }
            catch (NativeDesktopCleanupFailure error)
            {
                // Read/begin failures can precede a write owner. Retain health
                // in this existing runtime, never in a static desktop helper.
                if (write != null)
                    write.RetireWorker(error.Reason);
                if (WorkerRetirementReason == null)
                    WorkerRetirementReason = error.Reason;
                retired = true;
                var primary = error.OriginalFailure;
                throw new Failure(primary == null ? "execution_unknown" : primary.Code, error.Message,
                                  primary == null ? "reconnect and observe; do not replay the original input"
                                                  : primary.Next);
            }
            finally
            {
                PromoteWorkerRetirement();
            }
        }
        object PerformCore(string method, Dictionary<string, object> p, Request r)
        {
            if (method == "frameStream")
                return frames.Run(p);
            if (method == "dragState")
            {
                if (heldDrag == null) throw new Failure("unsupported_operation", "held drag state is unavailable");
                return heldDrag.State(p, r);
            }
            if (method == "finish")
            {
                Wire.Keys(p, "operation");
                string id = Wire.Str(p, "operation");
                if (id == operation)
                    FinishCurrent();
                if (!finished.ContainsKey(id))
                    throw new Failure("stale_target", "native operation is unknown or expired");
                return Wire.Obj("cleanup", finished[id]);
            }

            if (method == "begin")
            {
                Wire.Keys(p, "mode,target,intent", "clickContract,intentEvidence,actionIntentOffers,dispatchEvidence");
                string mode = Wire.Str(p, "mode");
                var intent = Wire.Object(p["intent"]);
                var target = NativeBinding.Resolve(p["target"], session, allowGlobal: true, allowInstallation: launch != null);
                bool global = NativeBinding.IsGlobal(target);
                bool installation = NativeBinding.IsInstallation(target);
                Wire.Keys(intent, global ? "kind,parameters,globalInput" : "kind,parameters");
                string kind = Wire.Str(intent, "kind");
                var parameters = Wire.Object(intent["parameters"]);
                bool writable = mode == "write";
                bool evidence = p.ContainsKey("dispatchEvidence");
                if (evidence && (!writable || Wire.Str(p, "dispatchEvidence") != "v1"))
                    throw new Failure("invalid_request", "dispatch evidence requires a write operation");
                bool clickV1 = p.ContainsKey("clickContract");
                if (global && (!writable || !Wire.Bool(intent, "globalInput") || clickV1))
                    throw new Failure("invalid_request", "global input requires an explicit primitive write intent");
                if (global)
                    NativeGlobalInput.Require(r.GlobalInputAllowed);
                string clickVersion = clickV1 ? Wire.Str(p, "clickContract") : null;
                if (clickV1 && ((clickVersion != "v1" && clickVersion != "v3") || !writable || kind != "click"))
                    throw new Failure("invalid_request", "a negotiated click contract requires a write click operation");
                bool actionIntentOffers = p.ContainsKey("actionIntentOffers");
                if (actionIntentOffers && (Wire.Str(p, "actionIntentOffers") != "v1" || !writable || installation ||
                    global || !(kind == "openMenu" || kind == "click" && clickVersion == "v3")))
                    throw new Failure("invalid_request", "action offers require an addressed menu or v3 click");
                bool intentEvidence = p.ContainsKey("intentEvidence");
                if (intentEvidence && (Wire.Str(p, "intentEvidence") != "v1" || !writable || installation || global ||
                    target["node"] == null || !new[] { "insert", "replace", "paste", "openMenu" }.Contains(kind)))
                    throw new Failure("invalid_request", "intent evidence requires an addressed element edit or menu");
                if (installation)
                {
                    if (!writable || (kind != "launch" && kind != "reopen") || parameters.Count != 0)
                        throw new Failure("invalid_request", "an application binding requires a launch or reopen intent");
                    if (kind == "launch") launch.Require(Wire.Str(target, "application"));
                    else if (!Wire.Str(target, "application").StartsWith("application:", StringComparison.Ordinal))
                        throw new Failure("invalid_request", "reopen requires a retained running application");
                }
                else if (writable)
                {
                    if (writer == null)
                        throw new Failure("unsupported_operation", "this native driver has no input execution provider");
                    writer.Validate(intent, target);
                }
                else if (mode != "read" || kind != "read" || parameters.Count != 0)
                    throw new Failure("invalid_request", "read operation requires an empty read intent");
                if (!writable && target["capture"] != null)
                    throw new Failure("invalid_request", "a capture binding is an input scope, not a new read scope");
                Expire();
                if (retired)
                    throw new Failure("execution_unknown", "native cleanup failed; this runtime is retired");
                if (operation != null)
                    throw new Failure("busy", "another native operation is active");
                r.Check();
                // Observe ownership across every directed write, including
                // the gap between point inspection and the first DOWN.
                var sameOwner = writable && !global && !installation && observeOwner != null
                    ? observeOwner(target) : null;
                bool companion = writable && !global && !installation && target["surface"] != null &&
                                 kind != "drag" && !NativeDragRequest.IsHeld(kind);
                bool heldLease = writable && heldDrag != null &&
                    heldDrag.Admit(kind, parameters, global, r, companion ? target : null);
                if (heldLease && companion)
                    NativeResourcePipeline.Acquire(false, target, r, reader, null, ref lease, ref retired);
                if (!installation && !heldLease)
                    NativeResourcePipeline.Acquire(writable, target, r, global ? null : reader,
                                                   writer == null ? null : new Func<Request, IDisposable>(writer.Acquire),
                                                   ref lease, ref retired);
                operation = Guid.NewGuid().ToString("N");
                original = target;
                deadline = r.Deadline;
                highStep = 0;
                write = writable ? new NativeWriteOperation(target, intent, clickV1, clickVersion == "v3",
                                                            intentEvidence, actionIntentOffers, sameOwner) : null;
                if (write != null && !installation && displayPointer != null)
                {
                    string displayOperation = operation;
                    var displayTarget = new Dictionary<string, object>(target);
                    write.DisplayPointer = (point, pulse, count, dragging) =>
                        displayPointer(displayOperation, displayTarget, point, pulse, count, dragging);
                }

                var begun = Wire.Obj("operation", operation, "target", new Dictionary<string, object>(original),
                                     "remainingMs", Math.Max(0, (int)Math.Floor(deadline - Wire.Now)));
                if (evidence)
                {
                    write.DispatchEvidence = true;
                    begun["dispatchEvidence"] = "v1";
                }
                if (intentEvidence)
                    begun["intentEvidence"] = "v1";
                if (actionIntentOffers)
                    begun["actionIntentOffers"] = "v1";
                if (clickV1)
                    begun["clickContract"] = clickVersion;
                return begun;
            }

            if (method == "reopenApplication")
            {
                Wire.Keys(p, "operation");
                if (launch == null || operation != Wire.Str(p, "operation") || write == null ||
                    !Equals(write.Intent["kind"], "reopen") || highStep != 0)
                    throw new Failure("stale_target", "the original application reopen request is no longer available");
                r.Deadline = Math.Min(r.Deadline, deadline);
                r.Check();
                highStep = 1;
                return launch.Reopen(original, r);
            }
            if (method == "execute")
                return Execute(p, r);
            if (method == "locatePoint")
            {
                Wire.Keys(p, "target,point");
                if (writer == null)
                    throw new Failure("unsupported_operation", "point location is unavailable");
                return writer.LocatePoint(binding(p["target"]), p["point"], r);
            }
            if (method == "capture")
                return captures.Run(p, r, new NativeOperationView(operation, original, write, deadline));
            if (method == "prepareObservation")
                return NativeObservationPreparationPipeline.Run(
                    p, r, new NativeOperationView(operation, original, write, deadline), binding,
                    reader as INativeReadPreparation, AcquireObservationPreparation);
            if (method != "inspect")
                throw new Failure("invalid_request", "v5 never dispatches legacy read or input commands");
            return queries.Run(p, r, new NativeOperationView(operation, original, write, deadline));
        }

        void AcquireObservationPreparation(Dictionary<string, object> target, Request r)
        {
            if (lease == null && writer != null)
                NativeResourcePipeline.Acquire(true, target, r, reader, writer.Acquire, ref lease, ref retired);
        }

        object Execute(Dictionary<string, object> p, Request r)
        {
            bool installation = original != null && NativeBinding.IsInstallation(original);
            if (installation ? launch == null : writer == null)
                throw new Failure("unsupported_operation", "this native driver has no input execution provider");
            Wire.Keys(p, "operation,step,command");
            string id = Wire.Str(p, "operation");
            long step = (long)Wire.Num(p, "step", 1, 9007199254740991, true);
            var command = Wire.Object(p["command"]);
            Wire.Keys(command, "kind,primitiveId,target,foreground");
            Wire.Str(command, "kind");
            Wire.Str(command, "primitiveId");
            Wire.Bool(command, "foreground");
            var target = NativeBinding.Resolve(command["target"], session, allowGlobal: true, allowInstallation: launch != null);
            if (operation == null || id != operation || write == null)
                throw new Failure("stale_target", "native write operation is unknown or expired");
            if (NativeBinding.IsGlobal(original) && step != 1)
                throw new Failure("invalid_request", "a global operation dispatches one primitive");
            if (installation && write != null && !Equals(write.Intent["kind"], "launch"))
                throw new Failure("invalid_request", "the original application intent cannot launch a new instance");
            if (installation != NativeBinding.IsInstallation(target) ||
                installation && (step != 1 || !NativeWriteOperation.Same(original, target)))
                throw new Failure("invalid_request", "an application launch dispatches one primitive in its original scope");
            Step prior;
            if (steps.TryGetValue(step, out prior))
            {
                bool same = command.Keys.All(k => k == "target"
                                                      ? NativeWriteOperation.Same(target, Wire.Object(prior.Command[k]))
                                                      : Equals(command[k], prior.Command[k]));
                if (!same)
                    throw new Failure("request_conflict", "step id reused with different input");
                return prior.Result;
            }

            if (step <= highStep)
                throw new Failure("request_conflict", "step result expired; input will not be repeated");
            if (write.InputTerminated)
            {
                r.Effect = true;
                throw new Failure(
                    "execution_unknown",
                    "this operation has unresolved input or incompatible preparation; it cannot send again");
            }

            r.Deadline = Math.Min(r.Deadline, deadline);
            highStep = step;
            bool cleanupFailure = false;
            try
            {
                r.Check();
                object result = installation ? launch.Execute(write, target, command, r)
                                             : writer.Execute(write, command, r, operation, step);
                // The addressed mouse/key owner may be in another process.
                // Its local paint clock cannot protect this worker's next
                // directory or capture. Record delivery (including uncertainty)
                // once, after the actual step and outside journal replay.
                if (noteVisualInput != null && !installation && !NativeBinding.IsGlobal(original) &&
                    !Equals(Wire.Object(result)["dispatch"], "notDispatched"))
                    noteVisualInput(target, (string)write.Intent["kind"]);
                if (write.InputRevoked)
                {
                    var record = Wire.Object(result);
                    if (!record.ContainsKey("impact") || record["impact"] == null)
                        record["impact"] = Wire.Obj("coverage", "partial", "effects", new object[0],
                                                    "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
                    Wire.Object(record["impact"])["revocationReason"] = write.RevocationReason ?? "directedOwner";
                }
                PromoteWorkerRetirement();
                PreserveRetiredReceipt(Wire.Object(result));
                var copy = new Dictionary<string, object>(command);
                copy["target"] = new Dictionary<string, object>(target);
                steps[step] = new Step { Command = copy, Result = result };
                stepOrder.Enqueue(step);
                while (stepOrder.Count > 32)
                    steps.Remove(stepOrder.Dequeue());
                var code = Wire.Object(result)["errorCode"] as string;
                if (code == "cancelled" || code == "deadline_exceeded" || write.Cleanup != "complete")
                    FinishCurrent();
                return result;
            }
            catch (NativeDesktopCleanupFailure)
            {
                cleanupFailure = true;
                throw;
            }
            catch (Failure error)
            {
                if (error.Code == "cancelled" || error.Code == "deadline_exceeded")
                    FinishCurrent();
                throw;
            }
            // Carry only this pending exception to Perform's existing owner.
            finally
            {
                if (!cleanupFailure)
                    Expire();
            }
        }
    }
}
