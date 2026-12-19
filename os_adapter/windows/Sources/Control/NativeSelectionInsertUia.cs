// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeUiaObjects : INativeSelectionInsertProvider
    {
        public NativeSelectionInsertOffer OfferSelectionInsert(Dictionary<string, object> target, string[] within,
                                                               Request request, out bool inheritedWindow)
        {
            inheritedWindow = false;
            if (target["node"] == null)
                return null; // Element-only first slice.
            try
            {
                return new NativeUiaKeyboard(store).SelectionInsertOffer(target, within, request, out inheritedWindow);
            }
            catch (COMException)
            {
                request.Check();
                return null;
            }
            catch (Failure error)
            {
                request.Check();
                // Optional capability absence cannot erase the existing
                // keyboard route. Identity/scope/modal/cancel/deadline propagate.
                if (error.Code != "input_unavailable" || request.Effect || request.Dispatched)
                    throw;
                return null;
            }
        }
    }
    internal sealed partial class NativeUiaKeyboard
    {
        internal NativeSelectionInsertOffer SelectionInsertOffer(Dictionary<string, object> binding, string[] within,
                                                                 Request request, out bool inheritedWindow)
        {
            var state = Read(binding, within, request, true);
            request.Check();
            var target = (Target)state.Native;
            inheritedWindow = target.Editor == null && target.InheritedWindow;
            if (target.Node == null || target.Editor != null || !state.Ready ||
                state.TextWritable != true)
                return null;
            var sequence = new Sequence(this, target, request);
            var facts = ((INativeSelectionInsertSequence)sequence).Read(request);
            return facts.Eligible && facts.Ready && facts.Enabled == true && facts.Writable == true
                       ? new NativeSelectionInsertOffer(sequence, facts)
                       : null;
        }
        sealed partial class Sequence : INativeSelectionInsertSequence
        {
            NativeSelectionInsertMechanism selectionMechanism;
            NativeSelectionInsertMechanism SelectionMechanism(Request request)
            {
                var classes = NativeCharacterWin32.ClassEvidence(focus, request);
                long style = NativeSelectionInsertWin32.Style(focus);
                request.Check();
                return NativeSelectionInsertMechanism.Resolve(classes, style, false);
            }
            NativeSelectionInsertState INativeSelectionInsertSequence.Read(Request request)
            {
                return NativeAppInsertRecipientFailure.Query(target.Node == null, request,
                                                             () => ReadSelectionInsert(request));
            }
            NativeSelectionInsertState ReadSelectionInsert(Request request)
            {
                owner.ValidateTarget(target, request);
                NativeRecipient(request);
                var state = new NativeSelectionInsertState();
                if (element == null || target.Editor != null || multiline ||
                    target.Node == null && pid != target.Window.Native.Pid)
                    return state;
                int? raw = NativeUiaBoundary.Property(element, AutomationElement.NativeWindowHandleProperty, request) as int?;
                var mechanism = raw.HasValue && raw != 0 && new IntPtr(raw.Value) == focus ? SelectionMechanism(request) : null;
                if (mechanism == null)
                {
                    if (selectionMechanism != null)
                        throw new Failure("input_unavailable", "the retained selection editor lost its native mechanism");
                    return state;
                }
                var sample = target.Node == null ? ReadPinnedInsertProperties(request, true) :
                    owner.ReadTextDispatchState(target, new NativeInputContract { Replacement = false }, request);
                state.Role = sample.Role;
                state.Enabled = sample.Enabled;
                state.Writable = sample.TextWritable;
                if ((selectionMechanism == null || selectionMechanism.Same(mechanism)) &&
                    IsLeaf(request) && StandaloneCharacterEdit(request) &&
                    NativeUiaBoundary.Property(element, AutomationElement.IsPasswordProperty, request) as bool? == false)
                {
                    request.Check();
                    var native = UiaElement.FromHandle(focus);
                    request.Check();
                    state.Eligible = native != null && NativeReadStore.Runtime(native) == runtime &&
                        UiaClient.Call(() => UiaClient.Current.CompareElements(element.Native, native.Native)) != 0;
                    request.Check();
                }
                if (!state.Eligible)
                {
                    if (target.Node == null && selectionMechanism != null)
                        throw new Failure("input_unavailable",
                                          "the retained App selection editor lost its declared mechanism or identity");
                    return state;
                }
                if (selectionMechanism == null)
                    selectionMechanism = mechanism; // Identity specification only, never permissions.
                // Only positively confirmed native selection-edit identity adds
                // this requirement to App's legacy fallback. Virtual/unknown
                // mechanisms keep their old keyboard capability and same pin.
                if (target.Node == null &&
                    (sample.Enabled != true || sample.TextWritable != true))
                    throw new Failure("input_unavailable",
                                      "the confirmed native App editor has no fresh enabled writable text declaration");
                state.Selection = NativeSelectionInsertWin32.Selection(focus, request);
                // Selection and provider queries may run application code.
                // Revalidate retained original target and receiver afterwards.
                owner.ValidateTarget(target, request);
                ValidateDispatchReceiver(request);
                owner.RequireExplicitWithin(target, request);
                ValidateDispatchFocus(request);
                NativeRecipient(request);
                state.Ready = true;
                return state;
            }
            void INativeSelectionInsertSequence.ValidateFinal(NativeSelectionInsertState state, Request request)
            {
                NativeAppInsertRecipientFailure.Query(target.Node == null, request,
                                                      () =>
                                                      {
                                                          ValidateSelectionInsertFinal(state, request);
                                                          return true;
                                                      });
            }
            void ValidateSelectionInsertFinal(NativeSelectionInsertState state, Request request)
            {
                request.Check();
                owner.ValidateTarget(target, request);
                ValidateDispatchReceiver(request);
                var writable =
                    target.Node == null
                        ? ReadPinnedInsertProperties(request, true)
                        : owner.ReadTextDispatchState(target, new NativeInputContract { Replacement = false }, request);
                if (writable.Enabled != true || writable.TextWritable != true)
                    throw new Failure(
                        "input_unavailable",
                        "the original selected edit no longer declares enabled writable text; no edit sent");
                // All retained-provider callbacks (including password and
                // edit mechanism evidence) precede the fresh focus sample.
                bool? password = NativeUiaBoundary.Property(target.Node == null ? element : target.Node.Element,
                                                            AutomationElement.IsPasswordProperty, request) as bool
                    ? ;
                var mechanism = SelectionMechanism(request);
                if (password != false || selectionMechanism == null || !selectionMechanism.Same(mechanism))
                    throw new Failure("input_unavailable",
                                      "the retained selection editor password or mechanism changed; no edit sent");
                owner.RequireExplicitWithin(target, request);
                ValidateDispatchFocus(request);
                // No retained-provider callback after this fresh focus query.
                // This is not an atomic UIA snapshot. Selection editing uses this object's
                // current selection, not an entry-time numeric range permit.
                // Recheck native readonly/enabled/class, lifetime/queue last.
                NativeInputAccess.RequireWindow(target.Window.Native.Handle);
                NativeInputAccess.RequireWindow(focus);
                var classes = NativeCharacterWin32.ClassIdentity(focus);
                long style = NativeSelectionInsertWin32.Style(focus);
                request.Check();
                if (selectionMechanism == null || classes.NativeClass != selectionMechanism.NativeClass ||
                    classes.RealClass != selectionMechanism.RealClass || !classes.Unicode ||
                    (style & (4 | 8 | 16 | 32 | 0x400 | 0x800 | 0x2000)) != 0 || !Native.IsWindowEnabled(focus) ||
                    !Native.IsWindowEnabled(target.Window.Native.Handle))
                    throw new Failure(
                        "input_unavailable",
                        "the original native selection editor became read-only, disabled or changed mechanism; no edit sent");
                NativeRecipient(request);
                request.Check();
            }
            IDisposable INativeSelectionInsertSequence.CreateBuffer(string text)
            {
                return NativeSelectionInsertWin32.CreateBuffer(text);
            }
            NativeSelectionInsertSendResult INativeSelectionInsertSequence.Send(IDisposable buffer, int timeoutMs)
            {
                return NativeSelectionInsertWin32.Send(focus, buffer, timeoutMs);
            }
        }
    }
}
