// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    internal sealed class InputTakenOver : Failure
    {
        internal InputTakenOver() : base("input_unavailable", "the user took over during directed input") { }
    }

    // An original address was inspected but it cannot identify the
    // requested control. This is local to that delivery mechanism.
    internal sealed class InputAddressUnavailable : Failure
    {
        internal readonly string Issue;

        internal InputAddressUnavailable(string issue, string detail) : base("input_unavailable", detail)
        {
            Issue = issue;
        }
    }

    internal sealed class NativeWriteOperation : INativeAppInsertPinOwner
    {
        // One foreground observation covers the entire operation, including
        // preparation, renewed offers and an alternate addressed edit.
        readonly Func<bool> sameOwner;
        internal string RevocationReason { get; private set; }
        internal bool DispatchEvidence;
        internal Action CheckReceiver;
        double slowestProbe;
        internal double ProbeReserve
        {
            get {
                // Keep one normal key pair (two 250 ms messages) and
                // measured address inspection time, inside the same lease.
                return Math.Min(2500, 500 + slowestProbe);
            }
        }
        internal bool UsedAddressReserve;
        // A short ordinary inspection may already have produced the address
        // contracts. Only the immediately following matching query can reuse them.
        internal object ReservedAddressResult;
        internal bool CanInspectAddress
        {
            get {
                // Bind validates the original receiver token and its ancestor
                // boundary for direct and normally resolved contracts alike.
                if (!DirectedInput || InputTerminated) return false;
                string kind = (string)Intent["kind"];
                return KeyboardIntent(kind) || kind == "paste" || kind == "click" || kind == "scroll" || kind == "focus";
            }
        }
        internal void ObservedProbe(double elapsed)
        {
            slowestProbe = Math.Max(slowestProbe, elapsed);
        }
        internal void CheckOwnership()
        {
            if (InputRevoked || sameOwner != null && !sameOwner())
            {
                if (!InputRevoked) RevocationReason = ForegroundHistory.Reason(sameOwner) ?? "ownershipChanged";
                InputRevoked = true;
                throw new InputTakenOver();
            }
        }
        internal readonly Dictionary<string, object> Original, Intent;
        internal Dictionary<string, object> Selected;
        internal string[] Within;
        INativeAppInsertRecipient appInsertRecipient;
        internal INativeAppInsertPinOwner AppInsertPin
        {
            get {
                return Selected != null && Same(Original, Selected) && Within.Length == 0 && Original["node"] == null &&
                               Original["instance"] != null && Original["rootWindow"] != null &&
                               Original["surface"] != null && Original["capture"] == null &&
                               (string)Intent["kind"] == "insert"
                           ? this
                           : null;
            }
        }
        INativeAppInsertRecipient INativeAppInsertPinOwner.AppInsertRecipient
        {
            get {
                return appInsertRecipient;
            }
        }
        void INativeAppInsertPinOwner.CaptureAppInsertRecipient(INativeAppInsertRecipient recipient)
        {
            if (AppInsertPin == null || recipient == null || InputTerminated)
                throw new Failure("invalid_request", "only a live App insert operation can retain a recipient");
            if (appInsertRecipient != null && !Object.ReferenceEquals(appInsertRecipient, recipient))
                throw new NativeAppInsertRecipientFailure(
                    new Failure("input_unavailable", "the operation already retained a different text recipient"));
            appInsertRecipient = recipient;
        }
        // The first forwarded receiver belongs to this operation. Rechecking
        // the same scope cannot select a sibling or change the proof source.
        Dictionary<string, object> receiverScope;
        NativeCurrentReceiverEvidence receiverEvidence;
        internal bool ExactEditor
        {
            get { return receiverEvidence != null && receiverEvidence.Source == "nativeEditor"; }
        }
        internal NativeCurrentReceiverEvidence Receiver(INativeCurrentReceiverProvider provider,
                                                         Dictionary<string, object> scope, Request request)
        {
            if (InputTerminated || Selected != null && (receiverScope == null || !VirtualKeyboard) ||
                receiverScope != null && !Same(receiverScope, scope))
                throw new Failure("invalid_request", "current receiver lookup must retain its original scope");
            ReservedAddressResult = null;
            var evidence = provider.Read(scope, request, VirtualKeyboard);
            if (!VirtualKeyboard) return evidence;
            if (receiverEvidence != null)
            {
                if (evidence.State != "confirmed" || evidence.Node != receiverEvidence.Node ||
                    (evidence.Source == "nativeEditor") != ExactEditor)
                    throw new Failure("input_unavailable", "the original local receiver or its evidence changed");
            }
            else if (evidence.State == "confirmed")
            {
                receiverScope = new Dictionary<string, object>(scope);
                receiverEvidence = evidence;
            }
            if (ExactEditor && evidence.EditorDocument.HasValue)
                Keyboard.Document.Observe(evidence.EditorDocument.Value);
            return evidence;
        }

        internal NativeInputContract UnavailableScrollPattern;
        internal INativeWindowKeyboardReceiver WindowKeyboardReceiver;
        internal readonly KeyboardSession Keyboard;
        internal readonly bool DirectedInput;
        internal static bool KeyboardIntent(string kind)
        {
            return kind == "key" || kind == "insert" || kind == "replace";
        }

        // Only keyboard operations own preparation and scalar progress.
        internal bool VirtualKeyboard { get { return Keyboard != null; } }
        bool legacyDispatched;
        internal bool SelectionPreparationStarted { get; private set; }
        bool selectionPending;
        internal bool InputRevoked;
        internal void BeginSelection()
        {
            SelectionPreparationStarted = selectionPending = true;
        }
        internal void SelectionReturned()
        {
            // A changed selection is observable preparation. A returned
            // selection alone did not send any of the replacement text.
            selectionPending = false;
        }
        internal readonly bool ClickV1, ClickEquivalence, IntentEvidence, ActionIntentOffers;
        internal readonly NativeClickProgress Click;
        // Legacy units retain their original terminal flag. Negotiated clicks
        // distinguish an unresolved call from the system's acceptance evidence.
        internal bool Dispatched
        {
            get {
                return legacyDispatched || Click != null && Click.HasRequestedInput;
            }

            set {
                legacyDispatched = value;
            }
        }

        internal bool InputTerminated
        {
            get {
                return WorkerRetirementReason != null || Dispatched || selectionPending || InputRevoked ||
                       Click != null && (Click.CallInFlight || !Click.ContinuationCompatible) || Cleanup != "complete";
            }
        }

        // A provider's failure code describes that provider. An addressed
        // alternative still has its own final identity, access and ownership
        // checks. Never infer zero submission from an exception's name.
        internal bool RouteUnavailable(Exception error, string code)
        {
            var failure = NativeAppInsertRecipientFailure.FailureForClassification(error);
            if (failure is InputTakenOver) InputRevoked = true;
            if (InputTerminated) return false;
            // A pinned selection edit can lose its mechanism while the
            // original window still accepts characters. Leave the pin
            // intact. An independent offer must validate its own address.
            if (error is NativeAppInsertRecipientFailure && failure == null)
                return false;
            // The journal above owns submission, not the diagnostic code.
            // Even execution_unknown can describe an optional preparation
            // that failed before the input call. Keep lifetime/parameter
            // errors, cancellation and lease failures terminal.
            return code == "input_unavailable" || code == "unsupported_operation" ||
                   code == "observation_incomplete" || code == "observation_unavailable" ||
                   code == "permission_required" || code == "blocked_by_modal" ||
                   code == "execution_failed" || code == "execution_unknown";
        }

        internal string Cleanup = "complete";
        internal string WorkerRetirementReason { get; private set; }
        internal void RetireWorker(string reason)
        {
            if (String.IsNullOrWhiteSpace(reason))
                throw new ArgumentException("retirement requires a reason");
            if (WorkerRetirementReason == null)
                WorkerRetirementReason = reason;
            Cleanup = "failed";
        }
        internal Action<NativePointerPoint, bool, int, bool> DisplayPointer;
        internal void Indicate(NativePointerPoint point, bool pulse = false, int count = 1, bool dragging = false)
        {
            try
            {
                if (DisplayPointer != null)
                    DisplayPointer(point, pulse, count, dragging);
            }
            catch
            {
            }
        }

        internal readonly Dictionary<string, NativeInputContract> Contracts =
            new Dictionary<string, NativeInputContract>();
        internal NativeWriteOperation(Dictionary<string, object> original, Dictionary<string, object> intent,
                                      bool clickV1 = false, bool clickEquivalence = false, bool intentEvidence = false,
                                      bool actionIntentOffers = false, Func<bool> sameOwner = null)
        {
            Original = new Dictionary<string, object>(original);
            Intent = Wire.Obj("kind", intent["kind"], "parameters",
                              new Dictionary<string, object>(Wire.Object(intent["parameters"])));
            // A validated surface belongs only to an object write. Desktop input
            // and application launches have no window-scoped receiver.
            object surface;
            DirectedInput = original.TryGetValue("surface", out surface) && surface is string;
            if (DirectedInput && KeyboardIntent((string)intent["kind"])) Keyboard = new KeyboardSession();
            this.sameOwner = sameOwner;
            IntentEvidence = intentEvidence;
            ActionIntentOffers = actionIntentOffers;
            ClickV1 = clickV1;
            ClickEquivalence = clickV1 && clickEquivalence;
            if (clickV1)
                Click = new NativeClickProgress();
        }

        internal static bool Same(Dictionary<string, object> a, Dictionary<string, object> b)
        {
            return a.Count == b.Count && a.All(p => b.ContainsKey(p.Key) && Equals(p.Value, b[p.Key]));
        }

        internal void Bind(Dictionary<string, object> target, string[] within)
        {
            if (InputTerminated)
                throw new Failure(
                    "execution_unknown",
                    "the operation has unresolved input or incompatible preparation; no new contract can be acquired");
            if (!Original.All(p => p.Key == "node" || Equals(p.Value, target[p.Key])) ||
                Original["node"] != null && !Same(Original, target))
                throw new Failure("stale_target", "the input target differs from the original request");
            if (receiverEvidence != null && (!Equals(target["node"], receiverEvidence.Node) ||
                !Equals(target["node"], receiverScope["node"]) && !within.Contains((string)receiverScope["node"])))
                throw new Failure("stale_target", "the input no longer addresses the selected receiver in scope");
            if (target["node"] == null && within.Length != 0)
                throw new Failure("invalid_request", "a window input target cannot have element ancestors");
            if (within.Contains((string)target["node"]))
                throw new Failure("invalid_request", "ancestor constraints must not include the target itself");
            if (Selected != null && (!Same(Selected, target) || !Within.SequenceEqual(within)))
                throw new Failure("stale_target", "the operation already selected another control or ancestor scope");
            if (Selected == null)
            {
                Selected = new Dictionary<string, object>(target);
                Within = (string[])within.Clone();
            }
        }
    }
}
