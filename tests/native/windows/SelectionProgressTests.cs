// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Threading;

namespace ComputerUse.Windows
{
    internal class SelectionProgressTests : INativeSelectionInsertSequence, IDisposable
    {
        bool reply, dirty;
        int sends;

        internal static void Run()
        {
            new SelectionProgressTests().Verify(true, false, true);
            new SelectionProgressTests().Verify(false, false, true);
            new SelectionProgressTests().Verify(true, true, true);
            new SelectionProgressTests().Verify(true, false, false);
            new SelectionProgressTests().Takeover();
            new Replacement().SelectionOnly(true);
            new Replacement().SelectionOnly(false);
            new PinnedSelection().IndependentRoute();
        }

        sealed class PinnedSelection : INativeAppInsertRecipient
        {
            public INativeKeyboardSequence Sequence { get { throw new NotSupportedException(); } }
            public NativeKeyboardState Read(Request request) { throw new NotSupportedException(); }
            public NativeSelectionInsertOffer OfferSelectionInsert(Request request) { throw new NotSupportedException(); }

            internal void IndependentRoute()
            {
                var target = Wire.Obj("node", null, "rootWindow", "A", "instance", "one",
                                      "surface", "original", "capture", null);
                var intent = Wire.Obj("kind", "insert", "parameters", Wire.Obj("text", "one"));
                foreach (bool negotiated in new[] { true, false })
                foreach (bool wrapped in new[] { false, true })
                foreach (string code in new[] { "input_unavailable", "stale_target", "cancelled" })
                {
                    var op = new NativeWriteOperation(target, intent, virtualInput: true) { DispatchEvidence = negotiated };
                    op.Bind(target, new string[0]);
                    op.AppInsertPin.CaptureAppInsertRecipient(this);
                    var result = Wire.Obj("retryReason", null);
                    var error = new Failure(code, "selection editor not available");
                    BuildObjectFailurePass.Run(wrapped ? new NativeAppInsertRecipientFailure(error) : error, op, result);
                    if (Equals(result["retryReason"], "routeUnavailable") != (negotiated && code == "input_unavailable") ||
                        op.AppInsertPin.AppInsertRecipient != this || op.Dispatched)
                        throw new Exception("An optional selection failure blocked independently addressed typing");
                }
            }
        }

        // Selection is acknowledged, but the control does not retain the
        // range. A different whole-value mechanism can still replace once.
        sealed class Replacement : SelectionProgressTests, INativeSelectionReplacementSequence
        {
            bool acknowledged;
            public void ValidateSelectionTarget(Request request) { }
            public NativeSelectionInsertSendResult SelectAll(int timeoutMs)
            { return new NativeSelectionInsertSendResult(acknowledged); }

            internal void SelectionOnly(bool replyReceived)
            {
                acknowledged = replyReceived;
                var request = new Request(CancellationToken.None, 2000);
                var target = Wire.Obj("node", "edit", "surface", "original");
                var intent = Wire.Obj("kind", "replace", "parameters", Wire.Obj("text", "one"));
                var operation = new NativeWriteOperation(target, intent, virtualInput: true) { DispatchEvidence = true };
                var result = Wire.Obj("dispatch", "notDispatched", "cleanup", "complete", "retryReason", null);
                var offer = new NativeSelectionInsertOffer(this, Read(request));
                try { NativeSelectionInsertPipeline.Run(offer, "one", operation, request, result); }
                catch (Failure error) { BuildObjectFailurePass.Run(error, operation, result); }
                if (sends != 0 || !request.Effect || !operation.SelectionPreparationStarted ||
                    operation.InputTerminated == replyReceived ||
                    Equals(result["retryReason"], "routeUnavailable") != replyReceived ||
                    !Equals(Wire.Object(result["inputProgress"])["acceptedAtLeast"], 0))
                    throw new Exception("A returned selection without text must leave an independent replacement available");
                if (replyReceived) operation.Bind(target, new string[0]);
            }
        }

        void Takeover()
        {
            var request = new Request(CancellationToken.None, 2000);
            var intent = Wire.Obj("kind", "insert", "parameters", Wire.Obj("text", "safe"));
            var operation = new NativeWriteOperation(Wire.Obj("node", "edit"), intent, virtualInput: true,
                                                     sameOwner: () => false);
            var result = Wire.Obj("dispatch", "notDispatched", "cleanup", "complete", "retryReason", null);
            try
            {
                NativeSelectionInsertPipeline.Run(new NativeSelectionInsertOffer(this, Read(request)), "safe",
                                                  operation, request, result);
                throw new Exception("Selection update ignored user takeover");
            }
            catch (InputTakenOver error) { BuildObjectFailurePass.Run(error, operation, result); }
            if (!operation.InputTerminated || sends != 0 || request.Effect || result["retryReason"] != null ||
                !Equals(Wire.Object(result["inputProgress"])["stopReason"], "userTakeover"))
                throw new Exception("Takeover may not authorize an alternate text route");
        }

        void Verify(bool acknowledge, bool failCleanup, bool enabled)
        {
            reply = acknowledge;
            dirty = failCleanup;
            var request = new Request(CancellationToken.None, 2000);
            const string value = "X\U0001F600";
            var intent = Wire.Obj("kind", "insert", "parameters", Wire.Obj("text", value));
            var operation = new NativeWriteOperation(Wire.Obj("node", "edit"), intent, virtualInput: enabled);
            var offer = new NativeSelectionInsertOffer(this, Read(request));
            var result = Wire.Obj("dispatch", "notDispatched", "cleanup", "complete");
            try { NativeSelectionInsertPipeline.Run(offer, value, operation, request, result); }
            catch (Failure) { if (acknowledge && !failCleanup) throw; }
            if (!operation.InputTerminated || sends != 1 || result.ContainsKey("inputProgress") != enabled)
                throw new Exception("Missing selection dispatch or unnegotiated progress");
            if (!enabled) return;
            var progress = Wire.Object(result["inputProgress"]);
            if (!Equals(progress["unit"], "utf16") || !Equals(progress["planned"], 3) ||
                !Equals(progress["acceptedAtLeast"], reply ? 3 : 0) || !Equals(progress["confirmedAtLeast"], 0) ||
                !Equals(progress["moreMayHaveRun"], !reply) ||
                !Equals(progress["stopReason"], dirty ? "cleanup" : reply ? null : "transport"))
                throw new Exception("Selection command did not retain its transport evidence");
        }

        public NativeSelectionInsertState Read(Request r)
        {
            return new NativeSelectionInsertState { Enabled = true, Writable = true, Eligible = true, Ready = true,
                Role = "Edit", Selection = new NativeSelectionInsertSelection { Start = 0, End = 0 } };
        }
        public void ValidateFinal(NativeSelectionInsertState state, Request r) { }
        public IDisposable CreateBuffer(string value) { return this; }
        public NativeSelectionInsertSendResult Send(IDisposable buffer, int timeout)
        { sends++; return new NativeSelectionInsertSendResult(reply); }
        public void Dispose() { if (dirty) throw new InvalidOperationException("buffer teardown"); }
    }
}
