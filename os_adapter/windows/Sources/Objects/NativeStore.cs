// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal sealed class NativeWindowRecord
    {
        internal bool? ObservedModal;
        internal ControlType ObservedPopupRole;
        internal Window Native;
        internal string Application, RootNode;
        // A hint for a cold keyboard queue, never a pinned node or a focus claim.
        internal string LastSelection;
        internal string ApplicationIdentifier, ApplicationName;
        internal string DisplayName
        {
            get { return ApplicationName ?? ApplicationIdentifier ?? Native.Name; }
        }
    }

    internal sealed class NativeWindowCatalogue
    {
        internal readonly List<NativeWindowRecord> Windows = new List<NativeWindowRecord>();
        // Complete Win32 name coverage may include unretained processes.
        // A name alone cannot establish a window or rule out a launch match.
        internal Dictionary<string, object>[] NativeProcessNames;
        internal bool RetainedAll
        {
            get { return NativeProcessNames != null && NativeProcessNames.All(row => row["application"] != null); }
        }
    }

    internal sealed class NativeNodeRecord
    {
        internal string Id, Surface, Runtime;
        internal bool HadChildren;
        internal UiaElement Element;
        internal NativeWindowRecord Window;
        internal NativeObservationScope Ownership;
        internal readonly NativeObservationAuthority Authority;
        internal NativeNodeRecord(NativeObservationScope ownership, string runtime, bool inherited)
        {
            Ownership = ownership;
            Authority = new NativeObservationAuthority(ownership, runtime, inherited);
        }
        internal bool ObservationOnly
        {
            get {
                return Authority.ObservationOnly || Outside;
            }
        }
        internal bool Outside
        {
            get {
                return Ownership.State == NativeOwnershipState.Outside;
            }
        }
        internal void ObserveParentBoundary(NativeNodeRecord parent)
        {
            // Child enumeration can expose a popup's list under its opening
            // combo even though Raw View gives that list a different parent.
            // Only positive outside evidence closes this capture's boundary;
            // missing HWNDs and known hosted fragments remain readable.
            if (!Ownership.Confirmed && parent != null && parent.Outside)
                Ownership = new NativeObservationScope(NativeOwnershipState.Outside,
                    "The observed Raw View parent belongs to another native window. " + parent.Ownership.Detail);
        }
        internal string ReferenceScope
        {
            get {
                return Ownership.Confirmed && !ObservationOnly
                           ? "nativeWindow"
                           : "observedRelation; ownership=" + Ownership.Name +
                                 "; input=" + (ObservationOnly ? "observationOnly" : "liveValidation") + "; " +
                                 Ownership.Detail;
            }
        }
        internal Dictionary<string, object> ReferenceScopeEvidence
        {
            get {
                return Wire.Obj("ownership", Ownership.Name, "input",
                                ObservationOnly ? "observationOnly" : "liveValidation", "detail",
                                NativeReadStore.Text(Ownership.Detail));
            }
        }
    }
    // One completed input identity/scope QUERY. These original store records
    // may be consumed locally before another provider callback, not retained
    // as permission for dispatch or a later scalar/request. Read observations
    // never produce this input-only result.
    internal sealed class NativeInputTargetIdentity
    {
        internal readonly NativeWindowRecord Window;
        internal readonly NativeNodeRecord Node;
        internal NativeInputTargetIdentity(NativeWindowRecord window, NativeNodeRecord node)
        {
            Window = window;
            Node = node;
        }
    }

    // Retention keeps native objects alive, not third-party UI or focus.
    internal sealed class NativeReadStore
    {
        readonly Func<UiaElement, string> identityQuery;
        internal NativeReadStore(Func<UiaElement, string> identity = null)
        {
            identityQuery = identity ?? Runtime;
        }
        readonly Dictionary<IntPtr, NativeWindowRecord> windows = new Dictionary<IntPtr, NativeWindowRecord>();
        readonly Dictionary<string, NativeWindowRecord> surfaces = new Dictionary<string, NativeWindowRecord>();
        readonly Queue<NativeWindowRecord> endedWindows = new Queue<NativeWindowRecord>();
        readonly Dictionary<string, string> applications = new Dictionary<string, string>();
        readonly Queue<string> applicationOrder = new Queue<string>();
        readonly NativeApplicationNames applicationNames = new NativeApplicationNames();
        readonly Dictionary<string, NativeNodeRecord> nodes = new Dictionary<string, NativeNodeRecord>();
        readonly Dictionary<string, string> identities = new Dictionary<string, string>();
        readonly Dictionary<UiaElement, Dictionary<string, string>> anonymous =
            new Dictionary<UiaElement, Dictionary<string, string>>();
        readonly Queue<string> nodeOrder = new Queue<string>();
        internal readonly HashSet<string> Pins = new HashSet<string>();
        internal object[] WindowCheckpoint()
        {
            return windows.Values
                .Select(item =>
                        {
                            var w = item.Native;
                            return (object)Wire.Obj("handle", w.Handle.ToInt64(), "pid", w.Pid, "started",
                                                    w.Started.ToString(), "window", w.Ref, "surface", w.Scope,
                                                    "instance", w.Selector, "name", w.Name, "application",
                                                    item.Application, "modal", item.ObservedModal,
                                                    "applicationIdentifier", item.ApplicationIdentifier,
                                                    "applicationName", item.ApplicationName);
                        })
                .ToArray();
        }

        internal void RestoreWindows(object[] checkpoint)
        {
            foreach (object raw in checkpoint)
            {
                var item = Wire.Object(raw);
                var handle = new IntPtr(Convert.ToInt64(item["handle"]));
                var w = new Window { Handle = handle,
                                     Pid = Convert.ToUInt32(item["pid"]),
                                     Started = Int64.Parse((string)item["started"]),
                                     Generation = Native.Generation(handle),
                                     Ref = (string)item["window"],
                                     Scope = (string)item["surface"],
                                     Selector = (string)item["instance"],
                                     Name = (string)item["name"] };
                try
                {
                    w.Validate();
                }
                catch (Failure)
                {
                    continue;
                }

                var entry = new NativeWindowRecord { Native = w, Application = (string)item["application"],
                                                     ObservedModal = item["modal"] as bool ? };
                object optional;
                if (item.TryGetValue("applicationIdentifier", out optional))
                    entry.ApplicationIdentifier = optional as string;
                if (item.TryGetValue("applicationName", out optional))
                    entry.ApplicationName = optional as string;
                windows[handle] = entry;
                surfaces[w.Scope] = entry;
                RememberApplication(ApplicationKey(w, entry.ApplicationIdentifier), entry.Application);
                applicationNames.Restore(entry.ApplicationIdentifier, entry.ApplicationName);
            }
        }

        internal static string Token(string kind)
        {
            return kind + ":" + Guid.NewGuid().ToString("N");
        }

        internal static string Runtime(UiaElement element)
        {
            var runtime = element.GetRuntimeId();
            return runtime.Length == 0 ? NativeAccessibleReference.Identity(element) : String.Join(".", runtime);
        }

        // Encoding borrows the identity already retained during collection;
        // reading this value performs no provider query or scope preparation.
        internal string EventNode(string surface, string runtime)
        {
            string id = NativeObservationAuthority.EventReference(identities, surface, runtime);
            if (id == null) return null;
            NativeNodeRecord node;
            return nodes.TryGetValue(id, out node) && node.Surface == surface && node.Runtime == runtime &&
                node.Element.Accessible == null ? id : null;
        }

        internal int[] ObservedRuntime(string id)
        {
            NativeNodeRecord node;
            return !nodes.TryGetValue(id, out node) || String.IsNullOrEmpty(node.Runtime) || node.Element.Accessible != null
                       ? null
                       : node.Runtime.Split('.').Select(Int32.Parse).ToArray();
        }

        internal static string Text(string value)
        {
            return value == null         ? ""
                   : value.Length > 4096 ? value.Substring(0, Char.IsHighSurrogate(value[4095]) ? 4095 : 4096)
                                         : value;
        }

        internal static void Note(List<string> notes, string value)
        {
            value = Text(value);
            if (notes.Count < 128 && !notes.Contains(value))
                notes.Add(value);
        }

        static string ApplicationKey(Window window, string identifier)
        {
            return window.Pid + ":" + window.Started + ":" + identifier;
        }

        void RememberApplication(string key, string application)
        {
            if (!applications.ContainsKey(key))
                applicationOrder.Enqueue(key);
            applications[key] = application;
            while (applicationOrder.Count > 4096)
                applications.Remove(applicationOrder.Dequeue());
        }

        string ApplicationToken(Window window, string identifier)
        {
            string key = ApplicationKey(window, identifier), token;
            if (!applications.TryGetValue(key, out token))
            {
                // The bounded history can forget a key while one of its
                // original windows is still live. A cache eviction must not
                // split a running application into two identities.
                var live = applications.Count < 4096 ? null : windows.Values.FirstOrDefault(entry =>
                    entry.Native.Pid == window.Pid && entry.Native.Started == window.Started &&
                    entry.ApplicationIdentifier == identifier);
                token = live == null ? Token("application") : live.Application;
                RememberApplication(key, token);
            }
            return token;
        }

        void RefreshApplication(NativeWindowRecord entry, Request r)
        {
            string identifier;
            try
            {
                identifier = NativeWindowApplication.Id(entry.Native.Handle);
            }
            catch (COMException)
            {
                identifier = null;
            }
            // A missing window property is not evidence that the process has
            // no AppsFolder ID. Notepad publishes that ID on the process.
            if (identifier == null)
                identifier = NativeWindowApplication.ProcessId(entry.Native.Pid);
            r.Check();
            if (identifier == null || identifier == entry.ApplicationIdentifier)
                return;
            // A successful Shell read can reclassify an existing HWND. A
            // missing property adds no new identity evidence to that lifetime.
            entry.Native.Validate();
            entry.Application = ApplicationToken(entry.Native, identifier);
            entry.ApplicationIdentifier = identifier;
            entry.ApplicationName = null;
        }

        internal NativeWindowRecord RetainWindow(IntPtr handle, Request r, bool identifyApplication = true,
                                                Dictionary<uint, Window> processes = null)
        {
            r.Check();
            NativeWindowRecord entry;
            if (windows.TryGetValue(handle, out entry))
            {
                try
                {
                    entry.Native.Validate();
                    if (identifyApplication)
                        RefreshApplication(entry, r);
                    return entry;
                }
                catch (NativeWindowEnded)
                {
                    RetireEnded(entry);
                }
            }

            // Live identities are bounded by actual HWND lifetimes. History
            // and response limits do not invalidate an unrelated new handle.
            uint pid = Native.PID(handle);
            long generation = Native.Generation(handle);
            var window = new Window { Handle = handle, Pid = pid, Generation = generation, Ref = Token("window"),
                                      Scope = Token("surface"), Selector = Token("instance") };
            // ProcessName may enumerate every process on .NET Framework.
            // Share metadata only within this scan. Validate each HWND and
            // process creation time independently, including on a cache hit.
            Window known;
            if (processes != null && processes.TryGetValue(pid, out known))
            {
                window.Started = known.Started;
                window.Name = known.Name;
                try { window.Validate(); }
                catch (NativeWindowEnded) { window.Name = null; }
            }
            if (window.Name == null)
            {
                using (var process = Process.GetProcessById((int)pid))
                {
                    window.Started = process.StartTime.ToUniversalTime().Ticks;
                    window.Name = process.ProcessName;
                }
                window.Validate();
                if (processes != null) processes[pid] = window;
            }
            r.Check();
            entry = new NativeWindowRecord { Native = window };
            if (identifyApplication)
                RefreshApplication(entry, r);
            if (entry.Application == null)
                entry.Application = ApplicationToken(window, null);
            windows[handle] = entry;
            surfaces[window.Scope] = entry;
            return entry;
        }

        // Protected processes can expose a process name even when StartTime
        // is denied. Never retain the inaccessible surface or use its name as
        // positive identity. Preserve it as a potential same-name conflict.
        static string UnretainedProcessName(IntPtr handle, Exception error)
        {
            var denied = error as System.ComponentModel.Win32Exception;
            if (denied == null || denied.NativeErrorCode != 5) return null;
            try
            {
                long generation = Native.Generation(handle);
                uint pid = Native.PID(handle);
                if (pid == 0) return null;
                using (var process = Process.GetProcessById((int)pid))
                {
                    string name = process.ProcessName;
                    if (String.IsNullOrWhiteSpace(name) || Native.PID(handle) != pid ||
                        Native.Generation(handle) != generation) return null;
                    return name;
                }
            }
            catch (System.ComponentModel.Win32Exception) { return null; }
            catch (ArgumentException) { return null; }
            catch (InvalidOperationException) { return null; }
        }

        internal NativeWindowCatalogue Catalog(Request r, List<string> notes, bool accessibility = true,
                                               double? captureDeadline = null)
        {
            r.Check();
            int primaryCount;
            bool primaryComplete;
            var current = NativeWindowDiscovery.Collect(r, notes, out primaryCount, out primaryComplete,
                                                        accessibility, captureDeadline);
            // Absence from the visible directory does not end a window's life.
            // Preserve its selector through hide/show and discovery failures;
            // retire only when the native identity actually becomes invalid.
            foreach (var h in windows.Keys.ToArray())
            {
                try
                {
                    windows[h].Native.Validate();
                }
                catch (NativeWindowEnded)
                {
                    RetireEnded(windows[h]);
                }
                catch (Failure)
                {
                    // A process/handle query gap does not end the retained lifetime.
                    // RetainWindow will still reject unverifiable visible entries.
                }
            }

            var result = new NativeWindowCatalogue();
            var processes = new Dictionary<uint, Window>();
            var primaryApplications = new Dictionary<string, string>();
            var unresolved = new HashSet<string>(StringComparer.Ordinal);
            for (int i = 0; i < current.Count; i++)
            {
                r.Check();
                bool primary = i < primaryCount;
                try
                {
                    var item = RetainWindow(current[i], r,
                        !captureDeadline.HasValue || Wire.Now < captureDeadline.Value - 200, processes);
                    result.Windows.Add(item);
                    if (primary)
                        primaryApplications[item.Application] = item.Native.Name;
                }
                catch (Failure error)
                {
                    if (error.Code == "cancelled" || error.Code == "deadline_exceeded")
                        throw;
                    // EnumWindows precedes optional desktop UIA work. A
                    // transient HWND can be gone by the time we retain it.
                    // Only a surviving, unidentified window can still
                    // conflict with a live process-name match.
                    if (!Native.IsWindow(current[i])) continue;
                    if (primary)
                        primaryComplete = false;
                    Note(notes, "Window changed during discovery: " + error.Message);
                }
                catch (Exception error)
                {
                    r.Check();
                    if (!Native.IsWindow(current[i])) continue;
                    if (primary && primaryComplete)
                    {
                        string name = UnretainedProcessName(current[i], error);
                        if (name == null) primaryComplete = false;
                        else unresolved.Add(name);
                    }
                    Note(notes, "Native window metadata unavailable: " + error.Message);
                }
            }

            if (primaryComplete && primaryApplications.Count + unresolved.Count <= 512)
                result.NativeProcessNames = primaryApplications.Select(item =>
                    Wire.Obj("application", item.Key, "name", Text(item.Value)))
                    .Concat(unresolved.Select(name => Wire.Obj("application", null, "name", name))).ToArray();
            applicationNames.Enrich(result.Windows, r, captureDeadline);
            return result;
        }

        internal void CloseApplicationNames()
        {
            applicationNames.Dispose();
        }

        internal Window ReopenTarget(string application, Request r)
        {
            // Visible, minimized and hidden are different from destroyed.
            // Enumerate without touching unrelated UIA providers. Reuse only
            // previously retained windows of this application lifetime.
            var current = Catalog(r, new List<string>(), false);
            var roots = current.Windows.Concat(windows.Values).Where(x => x.Application == application)
                .Select(x => x.Native).Distinct().ToList();
            Window minimized = null, hidden = null, otherMinimized = null, otherHidden = null;
            bool otherOpen = false;
            foreach (var window in roots)
            {
                r.Check();
                try { window.Validate(); }
                catch (NativeWindowEnded) { continue; }
                if (Native.Class(window.Handle) == "#32768" || DesktopDecorationWindow.IsDecoration(window.Handle))
                    continue;
                // Taskbar style and ownership indicate a preference for the
                // ordinary document. A tool may itself be the working window.
                bool other = Native.GetWindow(window.Handle, 4) != IntPtr.Zero ||
                             (Native.GetWindowLongPtr(window.Handle, -20).ToInt64() & 0x80) != 0;
                if (!Native.IsWindowVisible(window.Handle))
                {
                    if (other) otherHidden = otherHidden ?? window;
                    else hidden = hidden ?? window;
                }
                else if (Native.IsIconic(window.Handle))
                {
                    if (other) otherMinimized = otherMinimized ?? window;
                    else minimized = minimized ?? window;
                }
                else if (other) otherOpen = true;
                else return null;
            }
            if (minimized != null || hidden != null) return minimized ?? hidden;
            if (otherOpen) return null;
            if (otherMinimized != null || otherHidden != null) return otherMinimized ?? otherHidden;
            var old = endedWindows.FirstOrDefault(x => x.Application == application);
            if (old != null) NativeProcessLifetime.Require(old.Native.Pid, old.Native.Started);
            if (old == null && !applications.ContainsValue(application))
                throw new Failure("stale_target", "the application identity is no longer retained");
            throw new Failure("input_unavailable",
                "the retained application has no restorable window or independent background reopen endpoint");
        }

        internal object[] EndedWindows(string application)
        {
            return endedWindows.Where(item => item.Application == application)
                .Select(item => (object)Wire.Obj("window", item.Native.Ref, "surface", item.Native.Scope,
                                               "instance", item.Native.Selector)).ToArray();
        }

        internal void RetireEnded(NativeWindowRecord old)
        {
            var handle = old.Native.Handle;
            NativeWindowRecord current;
            if (!windows.TryGetValue(handle, out current) || !ReferenceEquals(old, current))
                return;
            windows.Remove(handle);
            surfaces.Remove(old.Native.Scope);
            endedWindows.Enqueue(old);
            while (endedWindows.Count > 4096)
                endedWindows.Dequeue();
            foreach (var id in nodes.Where(p => p.Value.Surface == old.Native.Scope).Select(p => p.Key).ToArray())
                Remove(id);
        }

        void Remove(string id)
        {
            NativeNodeRecord item;
            if (!nodes.TryGetValue(id, out item))
                return;
            nodes.Remove(id);
            if (item.Runtime != null)
                identities.Remove(item.Authority.IdentityKey(item.Surface, item.Runtime));
            else
            {
                Dictionary<string, string> retained;
                if (anonymous.TryGetValue(item.Element, out retained))
                {
                    retained.Remove(item.Surface);
                    if (retained.Count == 0)
                        anonymous.Remove(item.Element);
                }
            }
            Pins.Remove(id);
        }

        internal void Release()
        {
            Pins.Clear();
            Trim();
        }

        void Trim()
        {
            if (nodeOrder.Count > 32768)
            {
                var retained = nodeOrder.Where(nodes.ContainsKey).Distinct().ToArray();
                nodeOrder.Clear();
                foreach (string id in retained)
                    nodeOrder.Enqueue(id);
            }

            int remaining = nodeOrder.Count;
            while (nodes.Count > 8192 && remaining-- > 0)
            {
                string id = nodeOrder.Dequeue();
                if (Pins.Contains(id))
                    nodeOrder.Enqueue(id);
                else
                    Remove(id);
            }

            if (nodes.Count > 16384)
                throw new Failure("observation_incomplete", "native object retention budget exhausted");
        }

        internal IntPtr NativeHandle(UiaElement element, Request r)
        {
            bool ignored;
            return NativeHandle(element, r, out ignored);
        }
        internal IntPtr NativeHandle(UiaElement element, Request r, out bool inherited)
        {
            inherited = false;
            bool windowless = false;
            var seen = new HashSet<string>();
            for (int n = 0; n < 64 && element != null; n++)
            {
                r.Check();
                try
                {
                    int handle = element.Current.NativeWindowHandle;
                    if (handle != 0)
                    {
                        inherited = windowless;
                        return new IntPtr(handle);
                    }
                    if (n == 0) windowless = true;
                    string id = Runtime(element);
                    if (!String.IsNullOrEmpty(id) && !seen.Add(id)) return IntPtr.Zero;
                }
                catch (COMException) { r.Check(); }
                element = UiaClient.Parent(element);
            }

            return IntPtr.Zero;
        }
        sealed class ObservationAncestry : INativeObservationAncestry
        {
            readonly NativeWindowRecord window;
            readonly bool controlView;
            internal ObservationAncestry(NativeWindowRecord value, bool controlView = false)
            {
                window = value;
                this.controlView = controlView;
            }
            public string Identity(object element)
            {
                return Runtime((UiaElement)element);
            }
            public IntPtr Handle(object element)
            {
                return new IntPtr(((UiaElement)element).Current.NativeWindowHandle);
            }
            public bool Inside(IntPtr handle)
            {
                return Native.Inside(window.Native.Handle, handle);
            }
            public object Parent(object element)
            {
                if (controlView)
                    return UiaClient.Wrap(UiaClient.Call(() =>
                        UiaClient.Current.ControlViewWalker.GetParentElement(((UiaElement)element).Native)));
                return UiaClient.Parent((UiaElement)element);
            }
            public bool Desktop(object element)
            {
                return UiaClient.Call(() => UiaClient.Current.CompareElements(((UiaElement)element).Native,
                                                                              UiaClient.Current.GetRootElement())) != 0;
            }
        }
        NativeObservationScope ObserveScope(UiaElement element, NativeWindowRecord window, Request r)
        {
            return NativeObservationOwnership.Read(element, new ObservationAncestry(window), r);
        }
        internal bool Within(UiaElement element, NativeWindowRecord window, Request r, Action<IntPtr> nearest = null)
        {
            // UIA fragments may cross process/HWND boundaries (WebView hosts,
            // XAML islands). A foreign nearest HWND is not proof of a foreign
            // UI. Follow the live provider parent chain to our native root.
            var observed = NativeObservationOwnership.Read(element, new ObservationAncestry(window), r, nearest);
            if (!observed.ConfirmsOwner(() => NativeObservationOwnership.Read(
                    element, new ObservationAncestry(window, controlView: true), r)) &&
                !PublishesMenuItem(window.Native, element, r))
                return false;
            window.Native.Validate();
            return true;
        }

        internal static UiaElement PopupRoot(Window window)
        {
            const long WsPopup = 0x80000000L;
            if ((Native.GetWindowLongPtr(window.Handle, -16).ToInt64() & WsPopup) == 0 ||
                !Native.IsWindowVisible(window.Handle)) return null;
            var root = UiaElement.FromHandle(window.Handle);
            return root != null && root.Native.CurrentNativeWindowHandle == window.Handle ? root : null;
        }

        // A menu can span several popup HWNDs. UIA may publish the same
        // item under each of them but return only one parent path. Prove
        // membership from the original live surface in the other direction.
        static bool PublishesMenuItem(Window window, UiaElement item, Request r)
        {
            if (item.Accessible != null || item.Native.CurrentControlType != ControlType.MenuItem.Id) return false;
            var popup = PopupRoot(window);
            if (popup == null) return false;
            var id = item.GetRuntimeId();
            if (id.Length == 0) return false;
            var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                AutomationElement.RuntimeIdProperty.Id, id));
            r.Check();
            var peer = UiaClient.Call(() => popup.Native.FindFirst((NativeUIA.TreeScope)4, condition));
            r.Check();
            return peer != null && UiaClient.Call(() => UiaClient.Current.CompareElements(peer, item.Native)) != 0;
        }
        string ObserveRuntime(UiaElement element, Request r, ref NativeObservationScope ownership)
        {
            try
            {
                string runtime = identityQuery(element);
                r.Check();
                if (!String.IsNullOrEmpty(runtime))
                    return runtime;
                ownership = new NativeObservationScope(
                    ownership.State,
                    ownership.Detail + " Runtime identity is unavailable; validate the retained object directly.");
            }
            catch (Exception error)
            {
                NativeObservationOwnership.PropagateBoundary(error, r);
                ownership = new NativeObservationScope(
                    ownership.State, ownership.Detail + " Runtime identity query unavailable: " + Text(error.Message));
            }
            return null;
        }

        internal string Keep(UiaElement element, NativeWindowRecord window, Request r)
        {
            r.Check();
            window.Native.Validate();
            var ownership = ObserveScope(element, window, r);
            string runtime = ObserveRuntime(element, r, ref ownership);
            window.Native.Validate();
            r.Check();
            return Retain(element, window, runtime, ownership, false, r);
        }
        string Retain(UiaElement element, NativeWindowRecord window, string runtime, NativeObservationScope ownership,
                      bool inherited, Request r, Action validateStable = null)
        {
            var authority = new NativeObservationAuthority(ownership, runtime, inherited);
            string key = authority.IdentityKey(window.Native.Scope, runtime), id;
            if (runtime != null && identities.TryGetValue(key, out id))
            {
                NativeNodeRecord known;
                if (nodes.TryGetValue(id, out known))
                {
                    var identity = NativeObservationIdentity.Verify(
                        runtime, () => identityQuery(known.Element),
                        () => UiaClient.Call(
                                  () => UiaClient.Current.CompareElements(known.Element.Native, element.Native)) != 0,
                        r);
                    if (identity == NativeObservationIdentityState.Same)
                    {
                        // A live provider traversal may return a fresh COM
                        // object for the same runtime identity. Reusing its
                        // obsolete interface can retain a destroyed web
                        // fragment after a modal closes. Keep the identity,
                        // refresh the interface and current provenance;
                        // Node() still validates live ownership for input.
                        if (validateStable != null)
                            validateStable();
                        known.Element = element;
                        known.Ownership = ownership;
                        Pins.Add(id);
                        return id;
                    }
                    if (identity == NativeObservationIdentityState.Changed)
                        Remove(id);
                    else
                    {
                        // Do not replace an existing input object when native
                        // identity comparison contradicts or cannot establish
                        // equality. Preserve both observations; the new one
                        // receives no RuntimeId-based input binding.
                        ownership = new NativeObservationScope(
                            ownership.State,
                            ownership.Detail +
                                " Retained RuntimeId equality could not be independently confirmed; this separate reference is observation only.",
                            true);
                        runtime = null;
                    }
                }
            }
            if (runtime == null)
            {
                Dictionary<string, string> retained;
                if (anonymous.TryGetValue(element, out retained) && retained.TryGetValue(window.Native.Scope, out id) &&
                    nodes.ContainsKey(id))
                {
                    if (validateStable != null)
                        validateStable();
                    nodes[id].Ownership = ownership;
                    Pins.Add(id);
                    return id;
                }
            }
            if (validateStable != null)
                validateStable();
            id = Token("node");
            var item = new NativeNodeRecord(ownership, runtime, inherited) { Id = id, Surface = window.Native.Scope,
                                                                             Runtime = runtime, Element = element,
                                                                             Window = window };
            nodes[id] = item;
            if (runtime != null)
                identities[key] = id;
            else
            {
                Dictionary<string, string> retained;
                if (!anonymous.TryGetValue(element, out retained))
                {
                    retained = new Dictionary<string, string>();
                    anonymous[element] = retained;
                }
                retained[window.Native.Scope] = id;
            }
            nodeOrder.Enqueue(id);
            Pins.Add(id);
            Trim();
            return id;
        }

        internal NativeNodeRecord KeepObservedParent(NativeNodeRecord source, UiaElement parent, IntPtr? handle,
                                                     Request r)
        {
            r.Check();
            // KeepRelated has just observed identity and window provenance.
            // Consume that query result directly, without another identity
            // roundtrip for every sibling sharing this parent.
            return parent == null ? null : nodes[KeepRelated(parent, source, r, handle)];
        }

        // A provider can expose text children or virtualized placeholders with
        // no usable HWND/parent. Preserve that observation, without granting
        // the input authority provided by Node()'s independent live checks.
        internal string KeepRelated(UiaElement element, NativeNodeRecord source, Request r,
                                    IntPtr? observedHandle = null, string observedRuntime = null)
        {
            r.Check();
            source.Window.Native.Validate();
            // Read follows the observed relation; it does not need to repeat
            // an input ownership walk for every child. Check any directly
            // reported HWND and keep weaker provenance for HWND-less peers.
            // Node() still establishes live ancestry before any operation.
            NativeObservationScope ownership;
            try
            {
                var handle = observedHandle ?? new IntPtr(element.Current.NativeWindowHandle);
                r.Check();
                if (handle == IntPtr.Zero)
                    ownership = NativeObservationScope.DeferredRelation;
                else if (Native.Inside(source.Window.Native.Handle, handle))
                    ownership = new NativeObservationScope(NativeOwnershipState.Confirmed,
                                                           "Native HWND belongs to the selected window.");
                else
                {
                    ownership = ObserveScope(element, source.Window, r);
                    ownership.ForeignHandle = handle;
                }
            }
            catch (Exception error)
            {
                NativeObservationOwnership.PropagateBoundary(error, r);
                ownership =
                    NativeObservationScope.Unknown("Native relation HWND query unavailable: " + Text(error.Message));
            }
            string runtime = String.IsNullOrEmpty(observedRuntime) ? ObserveRuntime(element, r, ref ownership)
                                                                  : observedRuntime;
            source.Window.Native.Validate();
            r.Check();
            return Retain(element, source.Window, runtime, ownership, source.ObservationOnly, r);
        }

        // UIA can put an owned Window below the owner in Raw View. Exact
        // window reads already omit its pixels. Keep its declaration only
        // when the separate, live top-level surface is also known to Win32.
        internal bool SeparatelyOwnedWindow(NativeNodeRecord node, Request request)
        {
            IntPtr handle = node.Ownership.ForeignHandle;
            NativeWindowRecord other;
            if (handle == IntPtr.Zero || !windows.TryGetValue(handle, out other) ||
                other == node.Window || other.ObservedPopupRole == ControlType.Menu)
                return false;
            try
            {
                if (node.Element.Native.CurrentControlType != ControlType.Window.Id)
                    return false;
                other.Native.Validate();
                return Native.IsWindowVisible(handle) && Native.GetAncestor(handle, 2) == handle &&
                       Native.GetWindow(handle, 4) == node.Window.Native.Handle;
            }
            catch (Exception error)
            {
                NativeObservationOwnership.PropagateBoundary(error, request);
                return false;
            }
        }

        // Point/focus discovery is not an already observed child relation.
        // Its ownership must be queried explicitly before it can become an
        // ordinary reference; incomplete proof is retained for reading only.
        internal string KeepObservedCandidate(UiaElement element, NativeNodeRecord source, Request r,
                                              Action validateStable = null)
        {
            r.Check();
            source.Window.Native.Validate();
            var ownership = ObserveScope(element, source.Window, r);
            string runtime = ObserveRuntime(element, r, ref ownership);
            source.Window.Native.Validate();
            r.Check();
            return Retain(element, source.Window, runtime, ownership, source.ObservationOnly, r, validateStable);
        }

        internal NativeNodeRecord ReadNode(string id, string surface, Request r, bool requested = false)
        {
            r.Check();
            NativeNodeRecord item;
            if (!nodes.TryGetValue(id, out item) || item.Surface != surface)
            {
                // The validated HWND can outlive a worker's observation store.
                // Identify only a missing request binding, never a descendant,
                // a mismatched surface or a failed window-lifetime check.
                if (requested && item == null) r.Target = "observationNode";
                throw new Failure("stale_target",
                                  "native observation reference is expired or belongs to another window");
            }
            item.Window.Native.Validate();
            // A stale/virtualized native object is useful diagnostic evidence:
            // its individual fields will report unavailable. Do not turn one
            // inaccessible descendant into a failed whole-window read.
            if (item.Runtime != null)
            {
                try
                {
                    if (identityQuery(item.Element) != item.Runtime)
                        throw new Failure("stale_target", "native observation identity changed");
                }
                catch (Failure)
                {
                    throw;
                }
                catch (Exception error)
                {
                    NativeObservationOwnership.PropagateBoundary(error, r);
                }
            }

            Pins.Add(id);
            return item;
        }

        // Same-inspect relation paging only needs retention facts already
        // recorded. Re-querying live RuntimeId for every child does not add
        // membership evidence and dominates whole-window collection.
        internal NativeNodeRecord PeekRetained(string id, string surface, Request r)
        {
            r.Check();
            NativeNodeRecord item;
            if (!nodes.TryGetValue(id, out item) || item.Surface != surface)
                throw new Failure("stale_target",
                                  "native observation reference is expired or belongs to another window");
            Pins.Add(id);
            return item;
        }
        // A captured page returns its original opaque references, never a
        // newly enumerated object with a guessed identity. Missing optional
        // provider facts remain read-only uncertainty; positively destroyed
        // objects and window lifetimes invalidate the historical membership.
        internal NativeNodeRecord ReadCapturedNode(string id, string surface, Request r)
        {
            r.Check();
            NativeNodeRecord item;
            if (!nodes.TryGetValue(id, out item) || item.Surface != surface)
                throw new Failure("snapshot_expired",
                                  "captured native observation reference expired or belongs to another window");
            try
            {
                item.Window.Native.Validate();
            }
            catch (Failure error)
            {
                NativeObservationOwnership.PropagateBoundary(error, r);
                throw new Failure("snapshot_expired",
                                  "captured native observation window identity is no longer valid: " +
                                      Text(error.Message));
            }
            NativeCapturedNodeValidation.Verify(
                item.Runtime, () => identityQuery(item.Element),
                () => item.Element.GetCurrentPropertyValue(AutomationElement.ProcessIdProperty, true), r);
            try
            {
                item.Window.Native.Validate();
            }
            catch (Failure error)
            {
                NativeObservationOwnership.PropagateBoundary(error, r);
                throw new Failure("snapshot_expired", "captured native observation window changed during validation: " +
                                                          Text(error.Message));
            }
            r.Check();
            Pins.Add(id);
            return item;
        }
        internal NativeNodeRecord Node(string id, string surface, Request r, Action<IntPtr> nearest = null)
        {
            r.Check();
            NativeNodeRecord item;
            if (!nodes.TryGetValue(id, out item) || item.Surface != surface)
                throw new Failure("stale_target", "native element reference is expired or belongs to another window");
            item.Window.Native.Validate();
            r.Check();
            item.Authority.RequireInput();
            if (item.Outside)
                throw new Failure("stale_target", "the retained UIA reference belongs to a different window");
            try
            {
                // No new object is matched by name, geometry or a missing id.
                // Check the retained peer and its live owner even when a
                // provider temporarily stops publishing RuntimeId.
                NativeObservationIdentity.RequireOriginal(item.Runtime, () => identityQuery(item.Element), r);
                if (!Within(item.Element, item.Window, r, nearest))
                    throw new Failure(
                        "stale_target",
                        "the observed UIA element's current working-window ownership cannot be confirmed",
                        "read the desktop and select the intended window or popup; use a fresh desktop image for coordinate input");
            }
            catch (Failure)
            {
                throw;
            }
            catch (ElementNotAvailableException)
            {
                throw new Failure("stale_target", "native UIA element no longer exists");
            }
            catch (Exception error)
            {
                NativeObservationOwnership.PropagateBoundary(error, r);
                throw new Failure("stale_target",
                                  "native UIA identity or window ownership could not be verified for input: " +
                                      Text(error.Message));
            }

            Pins.Add(id);
            return item;
        }

        // A windowless UIA Window may be the presentation wrapper for
        // an inline Menu on an owned popup site. The native popup host is a
        // separate top-level window. Ownership alone does not make dialogs
        // or other independently rooted windows part of this lookup.
        internal bool InlineOwnedMenu(NativeNodeRecord node, IntPtr host, Request r)
        {
            var owner = node.Window.Native;
            IntPtr popup = Native.GetAncestor(host, 2);
            if (popup == IntPtr.Zero || Native.GetWindow(popup, 4) != owner.Handle ||
                !Native.IsWindowVisible(popup) || node.Element.Native.CurrentNativeWindowHandle != IntPtr.Zero)
                return false;
            r.Check();
            var menu = UiaClient.FirstChild(node.Element);
            if (menu == null || menu.Native.CurrentControlType != ControlType.Menu.Id ||
                menu.Native.CurrentIsOffscreen != 0 || !Within(menu, node.Window, r))
                return false;
            r.Check();
            return Native.GetAncestor(NativeHandle(menu, r), 2) == popup &&
                Native.IsWindowVisible(popup) && Native.GetWindow(popup, 4) == owner.Handle;
        }

        internal bool IsAttachedMenuCapture(NativeWindowRecord host, IntPtr capture, Request r)
        {
            // Reuse observed menu semantics, but revalidate every HWND and live
            // owner edge. Same-process or ordinary owned windows are not menus.
            var current = Native.GetAncestor(capture, 2);
            var seen = new HashSet<IntPtr>();
            for (int n = 0; n < 64 && current != IntPtr.Zero && seen.Add(current); n++)
            {
                r.Check();
                NativeWindowRecord menu;
                if (!windows.TryGetValue(current, out menu) || menu.ObservedPopupRole != ControlType.Menu)
                    return false;
                try
                {
                    menu.Native.Validate();
                }
                catch (Failure)
                {
                    return false;
                }
                if (!Native.IsWindowVisible(current) || Native.IsIconic(current))
                    return false;
                current = Native.GetWindow(current, 4);
                if (current == host.Native.Handle)
                    return true;
            }
            return false;
        }

        internal void RequireNoKnownModal(NativeWindowRecord window, Request r)
        {
            foreach (var candidate in surfaces.Values.Where(x => x.ObservedModal == true && x != window))
            {
                r.Check();
                try
                {
                    candidate.Native.Validate();
                }
                catch (Failure)
                {
                    continue;
                }

                if (!Native.IsWindowVisible(candidate.Native.Handle) || Native.IsIconic(candidate.Native.Handle))
                    continue;
                var current = Native.GetWindow(candidate.Native.Handle, 4);
                var seen = new HashSet<IntPtr>();
                for (int n = 0; n < 64 && current != IntPtr.Zero && seen.Add(current); n++)
                {
                    r.Check();
                    if (current == window.Native.Handle)
                        throw new Failure("blocked_by_modal",
                                          "an observed owned modal window blocks the captured window");
                    current = Native.GetWindow(current, 4);
                }
            }
        }

        internal NativeWindowRecord RetainedWindow(Dictionary<string, object> target)
        {
            object id;
            NativeWindowRecord record;
            return target.TryGetValue("surface", out id) && id is string &&
                surfaces.TryGetValue((string)id, out record) ? record : null;
        }

        internal IntPtr RetainedHandle(Dictionary<string, object> target)
        {
            var retained = RetainedWindow(target);
            return retained == null ? IntPtr.Zero : retained.Native.Handle;
        }

        internal NativeWindowRecord Validate(Dictionary<string, object> target, Request r, bool observation = false)
        {
            NativeNodeRecord ignored;
            return ValidateResolved(target, r, observation, out ignored);
        }
        internal NativeInputTargetIdentity ValidateInputTarget(Dictionary<string, object> target, Request r,
                                                               Action<IntPtr> nearest = null)
        {
            NativeNodeRecord node;
            var window = ValidateResolved(target, r, false, out node, nearest);
            return new NativeInputTargetIdentity(window, node);
        }
        NativeWindowRecord ValidateResolved(Dictionary<string, object> target, Request r, bool observation,
                                            out NativeNodeRecord node, Action<IntPtr> nearest = null)
        {
            node = null;
            r.Check();
            if (target["surface"] == null)
                return null;
            NativeWindowRecord selected;
            if (!surfaces.TryGetValue((string)target["surface"], out selected))
                throw new Failure("stale_target", "window surface was never observed or has expired");
            var root = surfaces.Values.FirstOrDefault(x => x.Native.Selector == (string)target["instance"] &&
                                                           x.Native.Ref == (string)target["rootWindow"]);
            if (root == null)
                throw new Failure("stale_target", "original working window is no longer retained");
            root.Native.Validate();
            if (!ReferenceEquals(selected, root))
                selected.Native.Validate();
            var seen = new HashSet<IntPtr>();
            IntPtr current = selected.Native.Handle;
            for (int n = 0; current != root.Native.Handle; n++)
            {
                r.Check();
                if (current == IntPtr.Zero || n >= 64 || !seen.Add(current))
                    throw new Failure("stale_target", "surface does not belong to the original working window");
                current = Native.GetWindow(current, 4);
            }

            if (target["node"] != null)
            {
                if (observation)
                    node = ReadNode((string)target["node"], (string)target["surface"], r, requested: true);
                else
                    node = Node((string)target["node"], (string)target["surface"], r, nearest);
            }

            return selected;
        }
    }
}
