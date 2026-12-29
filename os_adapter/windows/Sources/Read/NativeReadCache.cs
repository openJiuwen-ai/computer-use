// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    // One inspect, one cache. Full references keep execution possible; the
    // retained objects never acquire a session-long snapshot of property values.
    internal sealed class NativeReadCache
    {
        readonly UIA.IUIAutomationCacheRequest elementCache;
        UIA.IUIAutomationCacheRequest parentCache;
        readonly HashSet<int> cachedProperties;
        readonly UiaClient.Pattern[] requestedPatterns;
        readonly Action check;
        readonly Action<string> note;
        readonly Action<string, int, Exception> failedCachedRead;
        readonly Action<int, Exception> unavailableMember;
        readonly Dictionary<string, UiaElement> snapshots = new Dictionary<string, UiaElement>();
        readonly HashSet<string> uncached = new HashSet<string>();
        readonly HashSet<string> subtreeKeys = new HashSet<string>();
        readonly Dictionary<string, UiaElement> prefetchParents = new Dictionary<string, UiaElement>();
        readonly Dictionary<string, ArraySegment<UiaElement>> foregroundChildren;
        // Samples belong only to one exact BuildUpdatedCache proxy. A live
        // property fallback must never be stored here.
        sealed class BatchMember
        {
            internal string Runtime;
            internal NativeNodeRecord Body;
            internal object Role, Password, Offscreen, Focus, RawHandle;
            internal bool IsSnapshot;
        }
        readonly Dictionary<UiaElement, BatchMember> batch;
        readonly Dictionary<string, UiaClient.Pattern[]> patterns = new Dictionary<string, UiaClient.Pattern[]>();
        readonly NativeReadObjectKeys<UiaElement> keys;
        bool subtree;
        string prefetchFailure;
        internal string PrefetchFailure
        {
            get {
                return prefetchFailure;
            }
        }
        string Key(UiaElement e)
        {
            return keys.Get(e);
        }
        void UnavailableArrayMember(int index, Exception error)
        {
            NativeReadBackend.Status(error);
            check();
            note("UIA read array member " + index +
                 " unavailable; its position remains a gap and later members are preserved: " + error.Message);
        }

        internal NativeReadCache(IEnumerable<string> fields, Action check, Action<string> note,
                                 Action<string, int, Exception> failedCachedRead = null, bool foreground = false)
        {
            this.check = check;
            this.note = note;
            this.failedCachedRead = failedCachedRead;
            unavailableMember = UnavailableArrayMember;
            if (foreground)
            {
                foregroundChildren = new Dictionary<string, ArraySegment<UiaElement>>();
                batch = new Dictionary<UiaElement, BatchMember>();
            }
            keys = new NativeReadObjectKeys<UiaElement>(
                NativeReadStore.Runtime, () => NativeReadStore.Token("unidentified"), check,
                error =>
                {
                    NativeReadBackend.Status(error);
                    check();
                    note(
                        "UIA runtime identity unavailable; this object's properties retain an observation-local cache key: " +
                        error.Message);
                },
                (first, second) =>
                    UiaClient.Call(() => UiaClient.Current.CompareElements(first.Native, second.Native)) != 0,
                note);
            cachedProperties = RequestedProperties(fields);
            requestedPatterns = foreground ? ForegroundPatterns(fields) : UiaClient.Patterns;
            elementCache = UiaClient.Cache(cachedProperties.Concat(requestedPatterns.Select(p => p.Available)));
        }

        // Full reads publish the entire pattern inventory. A foreground
        // request only consumes action, editor and requested field patterns.
        static UiaClient.Pattern[] ForegroundPatterns(IEnumerable<string> fields)
        {
            var needed = new HashSet<int>(NativeUiaActions.Patterns.Values.Select(p => p.Id)) {
                ValuePattern.Pattern.Id, TextPattern.Pattern.Id, (int)UIA.UIA_PatternIds.UIA_TextChildPatternId,
                (int)UIA.UIA_PatternIds.UIA_TextPattern2Id
            };
            foreach (string name in fields)
            {
                if (name == "SupportedPatterns" || name == "UIA.Collection")
                    return UiaClient.Patterns;
                AutomationPattern pattern;
                if (NativeReadSchema.RequiredPatterns.TryGetValue(name, out pattern))
                    needed.Add(pattern.Id);
            }
            return UiaClient.Patterns.Where(p => needed.Contains(p.Id)).ToArray();
        }

        internal static HashSet<int> RequestedProperties(IEnumerable<string> fields)
        {
            var requested = new HashSet<int> { AutomationElement.RuntimeIdProperty.Id,
                                               AutomationElement.NativeWindowHandleProperty.Id,
                                               AutomationElement.IsPasswordProperty.Id };
            foreach (string name in fields)
            {
                AutomationProperty p;
                if (NativeReadSchema.Properties.TryGetValue(name, out p) ||
                    NativeReadSchema.TableRelations.TryGetValue(name, out p))
                    requested.Add(p.Id);
                int id;
                if (NativeReadSchema.ReadingProperties.TryGetValue(name, out id) ||
                    NativeReadSchema.ReadingRelations.TryGetValue(name, out id))
                    requested.Add(id);
                if (name == "LabeledBy")
                    requested.Add(AutomationElement.LabeledByProperty.Id);
            }
            return requested;
        }

        // Whole-window reads pay one provider walk here instead of one
        // BuildUpdatedCache per node. Element and paged reads keep the
        // existing per-node cache. A failed prefetch leaves that path in place.
        internal void PrefetchSubtree(UiaElement root)
        {
            check();
            prefetchFailure = null;
            var indexed = new List<string>();
            try
            {
                var request = elementCache.Clone();
                request.TreeScope = (UIA.TreeScope)7;
                var cachedRoot = root.Snapshot(request);
                check();
                RememberSubtree(cachedRoot, null, indexed, 0);
                subtree = subtreeKeys.Count != 0;
                if (!subtree)
                    prefetchFailure = "the provider returned an empty subtree";
            }
            catch (Exception error)
            {
                NativeReadBackend.Status(error);
                check();
                foreach (string id in indexed)
                {
                    snapshots.Remove(id);
                    subtreeKeys.Remove(id);
                    prefetchParents.Remove(id);
                }
                if (foregroundChildren != null)
                {
                    foregroundChildren.Clear();
                    batch.Clear();
                }
                subtree = false;
                prefetchFailure = error.Message;
            }
        }

        bool RememberSubtree(UiaElement element, UiaElement parent, List<string> indexed, int depth)
        {
            check();
            if (element == null || depth > 1999 || subtreeKeys.Count >= 4096)
                return true;
            // BuildUpdatedCache already requested RuntimeId. Keep that exact
            // sample for the key and its child edge, never for input checks.
            string runtime = batch == null ? null : ReadCachedRuntime(element, true);
            string id = keys.Get(element, runtime);
            if (!subtreeKeys.Add(id))
                return true;
            if (!snapshots.ContainsKey(id))
            {
                snapshots[id] = element;
                indexed.Add(id);
            }
            if (batch != null)
                batch[element] = new BatchMember { Runtime = runtime, IsSnapshot = snapshots[id] == element };
            if (parent != null)
                prefetchParents[id] = parent;
            UiaElement[] children;
            try
            {
                children = element.ReadCachedChildren(UnavailableArrayMember);
                check();
            }
            catch (Exception error)
            {
                NativeReadBackend.Status(error);
                check();
                note("UIA subtree children unavailable; this branch keeps the per-node cache: " + error.Message);
                return true;
            }
            if (children == null)
                return true;
            int retained = 0;
            for (int i = 0; i < children.Length; i++)
                if (RememberSubtree(children[i], element, indexed, depth + 1))
                    children[retained++] = children[i];
            if (foregroundChildren == null)
                return true;
            // Preserve these exact wrappers so traversing the tree does not
            // fetch a second array and compare a fresh UIA proxy per member.
            // A provider's empty cache still gets the live child fallback.
            // A nonempty list projected to zero is already accounted for.
            foregroundChildren[id] = new ArraySegment<UiaElement>(children, 0, retained);
            return parent == null || retained != 0 || KeepForegroundLeaf(element);
        }

        bool KeepForegroundLeaf(UiaElement element)
        {
            try
            {
                var item = batch[element];
                item.Offscreen = element.GetCachedPropertyValue(AutomationElement.IsOffscreenProperty, true);
                if (Equals(item.Offscreen, true))
                    item.Focus = element.GetCachedPropertyValue(AutomationElement.HasKeyboardFocusProperty, true);
                return NativeReadPrefetch.KeepForegroundBranch(0, item.Offscreen, item.Focus);
            }
            catch (Exception error)
            {
                NativeReadBackend.Status(error);
                check();
                return true;
            }
        }

        internal bool HasSubtree
        {
            get {
                return subtree;
            }
        }

        internal bool ProjectedChildren(UiaElement element)
        {
            ArraySegment<UiaElement> projection;
            return foregroundChildren != null && foregroundChildren.TryGetValue(Key(element), out projection) &&
                   projection.Count < projection.Array.Length;
        }

        BatchMember Member(UiaElement element)
        {
            BatchMember item;
            return batch != null && element != null && batch.TryGetValue(element, out item) ? item : null;
        }

        internal void RememberBody(NativeNodeRecord node)
        {
            var item = Member(node.Element);
            if (item != null)
                item.Body = node;
        }

        internal static bool CanReuseParent(NativeNodeRecord child, NativeNodeRecord parent,
                                            UiaElement peer, IntPtr? handle)
        {
            // A fresh live parent, a foreign HWND or an unverified replacement
            // must still go through KeepObservedParent. This is only the
            // boundary of an already admitted row in this same observation.
            if (parent.Element != peer || parent.Window != child.Window || parent.Surface != child.Surface)
                return false;
            if (parent.Ownership.ForeignHandle != IntPtr.Zero)
                return false;
            return NativeReadParentBoundary.CanReuseBody(handle, child.ObservationOnly, parent.ObservationOnly);
        }

        internal NativeNodeRecord RetainedParent(NativeNodeRecord child, UiaElement peer, IntPtr? handle)
        {
            var item = Member(peer);
            if (item == null || item.Body == null)
                return null;
            return CanReuseParent(child, item.Body, peer, handle) ? item.Body : null;
        }

        internal static int ControlTypeId(object role)
        {
            // Use the UIA decoder's registered types for raw IDs as well.
            // Unsupported or unrecognized roles cannot prove a non-window.
            if (role is int)
                role = UiaClient.Value(role, AutomationElement.ControlTypeProperty.Id);
            var type = role as ControlType;
            return type == null ? 0 : type.Id;
        }

        internal bool KnownNonWindow(UiaElement element)
        {
            var item = Member(element);
            int role = item == null ? 0 : ControlTypeId(item.Role);
            return role != 0 && role != ControlType.Window.Id;
        }

        object CachedValue(UiaElement snapshot, int property, BatchMember item)
        {
            if (item == null)
                return snapshot.GetCachedPropertyValue(property, true, unavailableMember);
            if (property == AutomationElement.NativeWindowHandleProperty.Id)
            {
                if (item.RawHandle == null)
                    item.RawHandle = snapshot.GetCachedPropertyValue(property, true, unavailableMember);
                return item.RawHandle;
            }
            if (property == AutomationElement.ControlTypeProperty.Id)
            {
                if (item.Role == null)
                    item.Role = snapshot.GetCachedPropertyValue(property, true, unavailableMember);
                return item.Role;
            }
            if (property == AutomationElement.IsPasswordProperty.Id)
            {
                if (item.Password == null)
                    item.Password = snapshot.GetCachedPropertyValue(property, true, unavailableMember);
                return item.Password;
            }
            if (property == AutomationElement.IsOffscreenProperty.Id && item.Offscreen != null)
                return item.Offscreen;
            if (property == AutomationElement.HasKeyboardFocusProperty.Id && item.Focus != null)
                return item.Focus;
            return snapshot.GetCachedPropertyValue(property, true, unavailableMember);
        }

        internal UiaElement Snapshot(UiaElement element)
        {
            check();
            string id = Key(element);
            UiaElement result;
            if (snapshots.TryGetValue(id, out result))
                return result;
            try
            {
                check();
                result = element.Snapshot(elementCache);
                check();
            }
            catch (Exception error)
            {
                check();
                result = element;
                uncached.Add(id);
                note("UIA property cache unavailable; bounded individual property reads used: " + error.Message);
            }

            snapshots[id] = result;
            return result;
        }

        internal object Get(UiaElement element, AutomationProperty property)
        {
            return Get(element, property.Id);
        }

        internal object Get(UiaElement element, int property)
        {
            // The exact indexed proxy is its own snapshot. Other wrappers
            // still resolve identity before sharing any cached properties.
            var item = Member(element);
            if (item == null || !item.IsSnapshot || !cachedProperties.Contains(property))
                return ResolveProperty(element, property);
            check();
            object value;
            try
            {
                value = CachedValue(element, property, item);
            }
            catch (InvalidOperationException error)
            {
                value = RecoverProperty(element, property, error);
            }
            check();
            return value;
        }

        object RecoverProperty(UiaElement element, int property, InvalidOperationException error)
        {
            return NativeCachedPropertyGate.Recover(error,
                () => element.GetCurrentPropertyValue(property, true, unavailableMember),
                failure =>
                {
                    if (failedCachedRead != null)
                        failedCachedRead(Key(element), property, failure);
                },
                check);
        }

        object ResolveProperty(UiaElement element, int property)
        {
            var snapshot = Snapshot(element);
            check();
            object value;
            // Cached relation values retain their actual native objects. The
            // collector still applies the same identity and scope handling;
            // caching a property never grants an object input authority.
            if (uncached.Contains(Key(element)) || !cachedProperties.Contains(property))
                value = element.GetCurrentPropertyValue(property, true, unavailableMember);
            else
            {
                value = NativeCachedPropertyGate.Read(
                    () => CachedValue(snapshot, property, Member(snapshot)),
                    () => element.GetCurrentPropertyValue(property, true, unavailableMember),
                    error =>
                    {
                        if (failedCachedRead != null)
                            failedCachedRead(Key(element), property, error);
                    },
                    check);
            }

            check();
            // Unsupported is a normal provider fact. Whole-window collection
            // records it without throwing once per missing field.
            return value;
        }

        internal UiaClient.Pattern[] Patterns(UiaElement element)
        {
            check();
            string id = Key(element);
            UiaClient.Pattern[] result;
            if (patterns.TryGetValue(id, out result))
                return result;
            var snapshot = Snapshot(element);
            result = snapshot.GetSupportedPatterns(!uncached.Contains(id), requestedPatterns);
            check();
            patterns[id] = result;
            return result;
        }
        // These properties belong only to the proxy returned by this exact
        // child/parent query. Never use a retained snapshot for input checks.
        internal IntPtr? RelationHandle(UiaElement member)
        {
            check();
            var item = Member(member);
            if (item != null)
            {
                try
                {
                    // Preserve the original unsupported marker for the field.
                    // Only the typed relation uses UIA's zero HWND default.
                    object value = CachedValue(member, AutomationElement.NativeWindowHandleProperty.Id, item);
                    if (value is int)
                        return new IntPtr((int)value);
                    if (ReferenceEquals(value, AutomationElement.NotSupported))
                        return IntPtr.Zero;
                }
                catch (Exception error)
                {
                    NativeReadBackend.Status(error);
                    check();
                }
            }
            try
            {
                // Use the same UIA default (zero) as Current.NativeWindowHandle.
                object handle = member.GetCachedPropertyValue(AutomationElement.NativeWindowHandleProperty);
                if (handle is int)
                    return new IntPtr((int)handle);
            }
            catch (Exception error)
            {
                NativeReadBackend.Status(error);
                check();
            }
            return null; // KeepRelated will read the live property.
        }

        internal bool TryPrefetchedParent(UiaElement element, out UiaElement parent, out IntPtr? handle)
        {
            parent = null;
            handle = null;
            if (!subtree)
                return false;
            string id = Key(element);
            if (!prefetchParents.TryGetValue(id, out parent) || parent == null)
                return false;
            if (NeedsLiveParent(element, parent))
                return false;
            handle = RelationHandle(parent);
            return true;
        }

        bool NeedsLiveParent(UiaElement element, UiaElement parent)
        {
            // A combo or menu can list a popup child whose Raw View parent is
            // another window. Those boundaries still need the live parent.
            return NativeReadParentBoundary.NeedsLiveParent(CachedControlType(element), CachedControlType(parent));
        }

        int CachedControlType(UiaElement element)
        {
            try
            {
                return ControlTypeId(Get(element, AutomationElement.ControlTypeProperty.Id));
            }
            catch (Exception error)
            {
                NativeReadBackend.Status(error);
                check();
            }
            return 0;
        }

        internal string CachedRuntime(UiaElement element)
        {
            if (!subtree)
                return null;
            var item = Member(element);
            return item != null ? item.Runtime : ReadCachedRuntime(element, false);
        }

        string ReadCachedRuntime(UiaElement element, bool prefetched)
        {
            try
            {
                var snapshot = prefetched ? element : Snapshot(element);
                if (!prefetched && uncached.Contains(Key(element)))
                    return null;
                object value = snapshot.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty.Id, true);
                var runtime = value as int[];
                if (runtime == null || runtime.Length == 0)
                    return null;
                return String.Join(".", runtime);
            }
            catch (Exception error)
            {
                NativeReadBackend.Status(error);
                check();
                return null;
            }
        }

        internal UiaElement Parent(UiaElement element, out IntPtr? handle)
        {
            // Query the real Raw View parent independently. A combo can expose
            // a popup under its children whose native parent is elsewhere.
            check();
            handle = null;
            UiaElement prefetched;
            IntPtr? prefetchedHandle;
            if (TryPrefetchedParent(element, out prefetched, out prefetchedHandle))
            {
                handle = prefetchedHandle;
                return prefetched;
            }
            try
            {
                if (parentCache == null)
                    parentCache = UiaClient.Cache(new[] { AutomationElement.NativeWindowHandleProperty.Id });
                var parent = UiaClient.Wrap(UiaClient.Call(
                    () => UiaClient.Current.RawViewWalker.GetParentElementBuildCache(element.Native, parentCache)));
                if (parent != null)
                    handle = RelationHandle(parent);
                check();
                return parent;
            }
            catch (Exception error)
            {
                NativeReadBackend.Status(error);
                check();
                handle = null;
                return UiaClient.Parent(element);
            }
        }

        internal NativeRootProbe.Leaf ProbeLeaf(UiaElement element, NativeRootProbe worker, Request request, double until)
        {
            // Only a genuinely empty Raw View batch needs the live probe.
            // A projected list with zero retained children can still be nonempty.
            var item = Member(element);
            ArraySegment<UiaElement> cached;
            if (item == null || !item.IsSnapshot || foregroundChildren == null ||
                !foregroundChildren.TryGetValue(Key(element), out cached) || cached.Array.Length != 0)
                return null;
            check();
            return worker.FirstChild(element, request, until);
        }

        internal NativeReadChildren Children(UiaElement element, bool preferSnapshot, NativeRootProbe.Leaf initial = null)
        {
            NativeReadChildren cached;
            if (TryPrefetchedChildren(element, out cached))
                return cached;
            var route = NativeReadChildRoutes.Inspect(
                () =>
                {
                    check();
                    var first = UiaClient.FirstChild(element);
                    check();
                    return first;
                },
                () =>
                {
                    check();
                    var cache = elementCache.Clone();
                    cache.TreeScope = (UIA.TreeScope)2;
                    var children = element.Snapshot(cache).ReadCachedChildren(UnavailableArrayMember);
                    check();
                    return children;
                },
                error =>
                {
                    check();
                    note("UIA first-child probe unavailable; cached children used: " + error.Message);
                },
                error =>
                {
                    check();
                    note("UIA children cache unavailable; bounded RawViewWalker used: " + error.Message);
                }, preferSnapshot, initial == null ? null : (Func<UiaElement>)initial.Read);
            if (initial != null)
                check();
            if (route.UseSnapshot)
                return new NativeReadChildren(CachedChildren(route.Cached), true);
            if (route.ConflictingEmptyCache)
                note(
                    "UIA cached children were empty but RawViewWalker exposed a child; the walker relation is sampled separately and cache completeness is unknown.");
            return new NativeReadChildren(WalkChildren(route.First), false, route.ConflictingEmptyCache);
        }

        bool TryPrefetchedChildren(UiaElement element, out NativeReadChildren children)
        {
            children = null;
            if (!subtree)
                return false;
            string id = Key(element);
            UiaElement snapshot;
            if (!subtreeKeys.Contains(id) || uncached.Contains(id) || !snapshots.TryGetValue(id, out snapshot))
                return false;
            ArraySegment<UiaElement> projected;
            if (foregroundChildren != null && foregroundChildren.TryGetValue(id, out projected))
            {
                if (projected.Array.Length == 0)
                    return false;
                children = new NativeReadChildren(CachedChildren(projected.Array, projected.Count), true);
                return true;
            }
            try
            {
                check();
                var cached = snapshot.ReadCachedChildren(UnavailableArrayMember);
                check();
                if (!NativeReadChildRoutes.UsePrefetchedChildren(cached))
                    return false;
                children = new NativeReadChildren(CachedChildren(cached), true);
                return true;
            }
            catch (Exception error)
            {
                NativeReadBackend.Status(error);
                check();
                note("UIA subtree children unavailable; per-node children used: " + error.Message);
                return false;
            }
        }

        IEnumerable<UiaElement> CachedChildren(UiaElement[] children, int limit = Int32.MaxValue)
        {
            for (int i = 0; i < children.Length && i < limit; i++)
            {
                check();
                var child = children[i];
                // A null/stale member is handled by the relation collector;
                // its position must not prevent later cached objects arriving.
                if (child != null)
                {
                    string id = Key(child);
                    if (!snapshots.ContainsKey(id))
                        snapshots[id] = child;
                }
                yield return child;
            }
        }
        IEnumerable<UiaElement> WalkChildren(UiaElement current)
        {
            while (current != null)
            {
                check();
                yield return current;
                check();
                current = UiaClient.NextSibling(current);
            }
        }
    }
}
