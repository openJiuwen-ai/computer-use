// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Threading;

namespace ComputerUse.Windows
{
    internal sealed class SelectionProgressTests : INativeSelectionInsertSequence, IDisposable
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
