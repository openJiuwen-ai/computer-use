// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    // Registration and removal share one windowless MTA in the isolated worker.
    // Callbacks never query a provider, retain senders, or publish UI facts.
    internal sealed class NativeReadEvents : IDisposable
    {
        [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
        internal sealed class Listener : UIA.IUIAutomationEventHandler, UIA.IUIAutomationPropertyChangedEventHandler, UIA.IUIAutomationStructureChangedEventHandler
        {
            readonly object gate = new object ();
            readonly string epoch = Guid.NewGuid().ToString("N");
            long sequence;
            readonly Dictionary<string, long> changes = new Dictionary<string, long>();
            bool active = true;
            internal string Token
            {
                get
                {
                    lock (gate)
                        return epoch + ":" + sequence;
                }
            }

            internal bool Owns(string token)
            {
                long version;
                lock (gate)
                    return token.StartsWith(epoch + ":", StringComparison.Ordinal) && Int64.TryParse(token.Substring(epoch.Length + 1), out version) && version >= 0 && version <= sequence;
            }

            internal void Stop()
            {
                lock (gate)
                {
                    active = false;
                    Monitor.PulseAll(gate);
                }
            }

            readonly NativeEventSource source = new NativeEventSource();

            readonly NativeEventSource values = new NativeEventSource();
            readonly NativeEventSource focus = new NativeEventSource();

            static string CachedRuntime(UIA.IUIAutomationElement sender)
            {
                if (sender == null) return null;
                try
                {
                    var ids = sender.GetCachedPropertyValueEx(AutomationElement.RuntimeIdProperty.Id, 1) as int[];
                    return ids == null || ids.Length == 0 || ids.Length > 128 ? null : String.Join(".", ids);
                }
                catch (COMException) { return null; }
                catch (InvalidComObjectException) { return null; }
            }

            void Changed(string kind, string runtime = null, bool isValue = false, bool losingFocus = false)
            {
                lock (gate)
                {
                    if (!active)
                        return;
                    source.Record(sequence, runtime);
                    if (kind == "focus" && !losingFocus)
                        focus.Record(sequence, runtime);
                    if (kind == "property" || kind == "text")
                        values.Record(sequence, isValue || kind == "text" ? runtime : null);
                    changes[kind] = ++sequence;
                    Monitor.PulseAll(gate);
                }
            }

            internal string[] KindsSince(string token, out string runtime, out string next,
                                         out string valueRuntime, out string focusRuntime)
            {
                lock (gate)
                {
                    long version = Int64.Parse(token.Substring(epoch.Length + 1));
                    runtime = active ? source.Since(version, sequence) : null;
                    valueRuntime = active ? values.Since(version, sequence) : null;
                    focusRuntime = active ? focus.Since(version, sequence) : null;
                    next = epoch + ":" + sequence;
                    return changes.Where(p => p.Value > version).Select(p => p.Key).ToArray();
                }
            }

            internal bool ChangedSince(string token)
            {
                lock (gate)
                    return active && token != epoch + ":" + sequence;
            }

            internal void Pause(int milliseconds)
            {
                lock (gate)
                {
                    if (active)
                        Monitor.Wait(gate, milliseconds);
                }
            }

            public void HandleAutomationEvent(UIA.IUIAutomationElement sender, int eventId)
            {
                Changed(eventId == 20014 ? "selection" : "text", CachedRuntime(sender));
            }

            public void HandlePropertyChangedEvent(UIA.IUIAutomationElement sender, int propertyId, object value)
            {
                bool focused = propertyId == AutomationElement.HasKeyboardFocusProperty.Id;
                Changed(focused ? "focus" : "property", CachedRuntime(sender),
                        propertyId == ValuePattern.ValueProperty.Id, focused && value is bool && !(bool)value);
            }

            public void HandleStructureChangedEvent(UIA.IUIAutomationElement sender, UIA.StructureChangeType kind, Array runtimeId)
            {
                Changed("structure");
            }
        }

        readonly NativeReadSubscription<Listener> subscriptions;
        // Only the subscription thread uses the following COM references.
        Listener listener;
        UIA.IUIAutomationElement root;
        UIA.IUIAutomation client;
        bool structure, properties, text, selection;
        volatile bool removalFailed;
        internal bool NeedsRestart { get { return removalFailed; } }

        internal NativeReadEvents()
        {
            subscriptions = new NativeReadSubscription<Listener>(Attach, Detach);
        }

        // Read and polled on the same serialized worker as the observation.
        // Desktop input and window moves can race or omit UIA notifications.
        uint? desktopInput;
        Native.RECT desktopRect;

        internal void PrimeForeground(NativeWindowRecord selected)
        {
            // Registration may overlap root discovery. It grants no token
            // until Observe actually sees a fully connected listener.
            subscriptions.Observe(selected, true);
        }

        internal string Observe(NativeWindowRecord selected, bool foreground)
        {
            selected.Native.Validate();
            var active = subscriptions.Observe(selected, foreground);
            desktopInput = null;
            if (foreground && active != null)
            {
                IntPtr hwnd = selected.Native.Handle;
                if (hwnd == Native.GetForegroundWindow() && Native.GetWindowRect(hwnd, out desktopRect))
                    desktopInput = NativeDesktopImpact.LastActivity;
            }
            return active == null ? null : active.Token;
        }

        bool SameDesktop(NativeWindowRecord selected)
        {
            IntPtr hwnd = selected.Native.Handle;
            Native.RECT current;
            if (!desktopInput.HasValue || desktopInput != NativeDesktopImpact.LastActivity)
                return false;
            return hwnd == Native.GetForegroundWindow() && Native.GetWindowRect(hwnd, out current) &&
                   desktopRect.Box == current.Box;
        }

        static int[] WatchedProperties(bool foreground)
        {
            // The desktop also publishes geometry, range, read-only and
            // password state. Keep background event filtering unchanged.
            if (foreground)
                return NativeReadSchema.Properties.Values.Select(p => p.Id)
                    .Concat(UiaClient.Patterns.Select(p => p.Available))
                    .Concat(new[] { AutomationElement.LabeledByProperty.Id }).Distinct().ToArray();
            return new[] {
                AutomationElement.HasKeyboardFocusProperty.Id, AutomationElement.NameProperty.Id,
                AutomationElement.IsEnabledProperty.Id, AutomationElement.IsOffscreenProperty.Id,
                ValuePattern.ValueProperty.Id, TogglePattern.ToggleStateProperty.Id,
                ExpandCollapsePattern.ExpandCollapseStateProperty.Id, SelectionItemPattern.IsSelectedProperty.Id
            };
        }

        Listener Attach(NativeWindowRecord selected, bool foreground)
        {
            if (NeedsRestart) return null;
            try
            {
                selected.Native.Validate();
                listener = new Listener();
                client = UiaClient.Current;
                using (UiaClient.TransactionBudget(300))
                {
                    root = UiaElement.FromHandle(selected.Native.Handle).Native;
                    UIA.IUIAutomationCacheRequest cache;
                    try { cache = UiaClient.Cache(new int[] { AutomationElement.RuntimeIdProperty.Id }); }
                    catch (COMException) { cache = null; }
                    client.AddStructureChangedEventHandler(root, (UIA.TreeScope)5, null, listener);
                    structure = true;
                    // HasKeyboardFocus changes are scoped. Global focus
                    // callbacks cannot be restricted to the selected window.
                    client.AddPropertyChangedEventHandler(root, (UIA.TreeScope)5, cache, listener,
                                                          WatchedProperties(foreground));
                    properties = true;
                    client.AddAutomationEventHandler(20015, root, (UIA.TreeScope)5, cache, listener);
                    text = true;
                    client.AddAutomationEventHandler(20014, root, (UIA.TreeScope)5, cache, listener);
                    selection = true;
                }

                selected.Native.Validate();
                return listener;
            }
            catch
            {
                Detach();
                return null;
            }
        }

        internal object Wait(string session, NativeWindowRecord selected, string after, int milliseconds,
                             Request request, NativeReadStore store)
        {
            double start = Wire.Now, end = Math.Min(request.Deadline, start + milliseconds);
            string reason = "unavailable";
            var active = subscriptions.Current(selected,
                milliseconds == 0 ? (Func<NativeWindowRecord, bool>)SameDesktop : null);
            if (active != null && active.Owns(after))
            {
                reason = "timeout";
                while (true)
                {
                    request.Check();
                    selected.Native.Validate();
                    if (active.ChangedSince(after))
                    {
                        reason = "event";
                        break;
                    }

                    int left = (int)Math.Ceiling(end - Wire.Now);
                    if (left <= 0)
                        break;
                    active.Pause(Math.Min(20, left));
                }
            }

            request.Check();
            selected.Native.Validate();
            string runtime = null, next = null, valueRuntime = null, focusRuntime = null;
            var kinds = reason == "unavailable" ? new string[0] : active.KindsSince(
                after, out runtime, out next, out valueRuntime, out focusRuntime);
            if (reason != "unavailable")
                reason = kinds.Length == 0 ? "timeout" : "event";
            var result = Wire.Obj("kind", "readChange", "session", session, "surface", selected.Native.Scope,
                                  "after", after, "reason", reason, "events", kinds,
                                  "elapsedMs", Math.Max(0, (int)(Wire.Now - start)));
            string node = store.EventNode(selected.Native.Scope, runtime);
            string valueNode = store.EventNode(selected.Native.Scope, valueRuntime);
            string focusNode = store.EventNode(selected.Native.Scope, focusRuntime);
            if (node != null) result["sourceNode"] = node;
            if (valueNode != null) result["valueSourceNode"] = valueNode;
            if (focusNode != null) result["focusSourceNode"] = focusNode;
            if (node != null || valueNode != null) result["nextToken"] = next;
            return result;
        }

        public void Dispose() { subscriptions.Dispose(); }

        void Detach()
        {
            if (listener == null)
                return;
            // Disable first; COM may deliver a late callback after removal.
            // Its CCW retains the managed object for as long as COM needs it.
            var old = listener;
            old.Stop();
            try
            {
                using (UiaClient.TransactionBudget(300))
                {
                    if (text)
                        try
                        {
                            client.RemoveAutomationEventHandler(20015, root, old);
                        }
                        catch
                        {
                            removalFailed = true;
                        }

                    if (selection)
                        try
                        {
                            client.RemoveAutomationEventHandler(20014, root, old);
                        }
                        catch
                        {
                            removalFailed = true;
                        }

                    if (properties)
                        try
                        {
                            client.RemovePropertyChangedEventHandler(root, old);
                        }
                        catch
                        {
                            removalFailed = true;
                        }

                    if (structure)
                        try
                        {
                            client.RemoveStructureChangedEventHandler(root, old);
                        }
                        catch
                        {
                            removalFailed = true;
                        }
                }
            }
            catch
            {
                removalFailed = true;
            }
            finally
            {
                listener = null;
                root = null;
                client = null;
                structure = properties = text = selection = false;
            }
        }
    }
}
