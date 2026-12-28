// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Text;

namespace ComputerUse.Windows
{
    // The wire graph owns no UIA objects. Native bindings stay in their
    // existing store; this encoder preserves collection records and edges.
    internal sealed class NativeObservationReference
    {
        internal readonly string Id;
        internal NativeObservationReference(string id)
        {
            Id = id;
        }
    }

    internal sealed class NativeObservationValue
    {
        internal readonly string Type;
        internal readonly object Data;
        internal readonly object[] Metadata;
        internal string Api;
        internal NativeObservationValue(string type, object data, params object[][] metadata)
        {
            Type = type;
            Data = data;
            Metadata = metadata;
        }
    }

    internal sealed class NativeObservationGap
    {
        internal readonly string Reason, Detail;
        internal NativeObservationGap(string reason, string detail)
        {
            Reason = reason;
            Detail = detail;
        }
    }

    internal sealed class NativeObservationTraversal
    {
        readonly HashSet<string> required = new HashSet<string>();
        readonly bool capped;
        internal readonly int MaxNodes;

        internal NativeObservationTraversal(int maximum, int relations)
        {
            MaxNodes = Math.Min(maximum, 16384 / relations);
            capped = MaxNodes < maximum;
        }

        internal int ChildPageLimit(int collectedNodes, int remainingEdges)
        {
            // Edge collection has already sampled the provider's complete
            // membership. Publish enough of that capture to fill this read's
            // remaining traversal budget instead of imposing a second,
            // unrelated 128-child ceiling. Small root-only queries retain
            // their prior declaration-page size; explicit pages stay separate.
            return Math.Min(remainingEdges, Math.Min(1999, Math.Max(128, MaxNodes - collectedNodes)));
        }

        internal void Reference(string id, bool expand)
        {
            if (expand)
                required.Add(id);
        }

        internal static bool IncludesBody(NativeNodeRecord node, bool strictWindow)
        {
            return !strictWindow || !node.Outside;
        }

        internal string[] Unread(HashSet<string> seen, List<string> notes, HashSet<string> outside = null)
        {
            // A complete edge can name a declaration beyond the requested traversal.
            // The graph keeps all such edge targets without claiming an omitted body.
            var unread = required.Where(id => !seen.Contains(id) && (outside == null || !outside.Contains(id))).ToArray();
            if (unread.Length != 0)
            {
                if (capped && seen.Count >= MaxNodes)
                    NativeReadStore.Note(notes, "The requested traversal reached its relation-status node limit.");
                NativeReadStore.Note(notes, "Some requested related nodes remain unread.");
            }
            return unread;
        }
    }

    internal static class NativeObservationGraph
    {
        // A cap on the actual typed graph, before it is encoded by both
        // worker and supervisor. The collector's raw-row budget is separate.
        const int WireBudget = 4 * 1024 * 1024;

        internal static object[] Pair(string key, object value)
        {
            return new object[] { key, Value(value) };
        }

        internal static Dictionary<string, object> Value(object value, string type = null, object[] metadata = null,
                                                         Func<object, NativeObservationReference> opaque = null)
        {
            var annotated = value as NativeObservationValue;
            if (annotated != null)
                return Value(annotated.Data, annotated.Type, annotated.Metadata, opaque);
            object data;
            var reference = value as NativeObservationReference;
            var gap = value as NativeObservationGap;
            var record = value as IDictionary<string, object>;
            var bytes = value as byte[];
            var text = value as string;
            bool unpaired = false;
            if (text != null)
                for (int i = 0; i < text.Length; i++)
                {
                    if (Char.IsHighSurrogate(text[i]))
                    {
                        if (i + 1 < text.Length && Char.IsLowSurrogate(text[i + 1]))
                            i++;
                        else
                        {
                            unpaired = true;
                            break;
                        }
                    }
                    else if (Char.IsLowSurrogate(text[i]))
                    {
                        unpaired = true;
                        break;
                    }
                }

            if (reference != null)
            {
                data = Wire.Obj("ref", reference.Id);
                type = type ?? "IUIAutomationElement";
            }
            else if (gap != null)
                data = Wire.Obj("fields",
                                new[] { new object[] { null, Wire.Obj("issue", Issue(gap.Reason, gap.Detail)) } });
            else if (bytes != null)
                data = Wire.Obj("bytes", Convert.ToBase64String(bytes));
            else if (unpaired)
            {
                // Framework JSON can write a raw surrogate that stdout's UTF-8
                // encoder replaces. Preserve the original UTF-16 code units.
                var units = new byte[text.Length * 2];
                for (int i = 0; i < text.Length; i++)
                {
                    units[i * 2] = (byte)text[i];
                    units[i * 2 + 1] = (byte)(text[i] >> 8);
                }

                data = Wire.Obj("bytes", Convert.ToBase64String(units));
                metadata =
                    (metadata ?? new object[0]).Concat(new object[] { Pair("string_encoding", "utf-16le") }).ToArray();
            }
            else if (value is decimal)
            {
                int[] bits = Decimal.GetBits((decimal)value);
                data = Wire.Obj("fields", new[] { "low", "middle", "high", "flags" }
                                              .Select((name, index) => new object[] { name, Value(bits[index]) })
                                              .ToArray());
            }
            else if (record != null && record.Count == 2 && record.ContainsKey("nativeType") &&
                     Equals(record["nativeType"], "UIA.Double") && record.ContainsKey("value") &&
                     new[] { "NaN", "+Infinity", "-Infinity" }.Contains(record["value"] as string))
            {
                string name = Convert.ToString(record["value"]);
                data = Wire.Obj("float", name == "NaN" ? "nan" : name == "+Infinity" ? "inf" : "-inf");
                type = type ?? "UIA.Double";
            }
            else if (record != null)
            {
                // These are toolkit-created records, not provider COM types.
                // Assembly-qualified Dictionary arguments repeat hundreds of
                // bytes without adding any native fact to the typed fields.
                type = type ?? "record";
                var fields = new object[record.Count][];
                int next = 0;
                foreach (var item in record)
                    fields[next++] = new object[] { item.Key, Value(item.Value, opaque: opaque) };
                data = Wire.Obj("fields", fields);
            }
            else if (value is double && (Double.IsNaN((double)value) || Double.IsInfinity((double)value)))
                data = Wire.Obj("float", Double.IsNaN((double)value) ? "nan" : (double)value > 0 ? "inf" : "-inf");
            else if (value is double && (double)value == 0 && BitConverter.DoubleToInt64Bits((double)value) < 0)
                data = Wire.Obj("float", "-0");
            else if (value is IEnumerable && !(value is string))
            {
                // Retain explicitly annotated native arrays; unannotated
                // generic collections are only the encoder's own container.
                if (value.GetType().IsGenericType)
                    type = type ?? "array";
                data = Wire.Obj(
                    "items", ((IEnumerable)value).Cast<object>().Select(item => Value(item, opaque: opaque)).ToArray());
            }
            else if (value == null || value is string || value is bool || value is byte || value is sbyte ||
                     value is short || value is ushort || value is int || value is uint || value is long ||
                     value is ulong || value is float || value is double)
                data = value;
            else
            {
                if (opaque == null)
                    throw new Failure("observation_incomplete",
                                      "a native result requires an opaque resource binding: " +
                                          value.GetType().FullName);
                var retained = opaque(value);
                if (retained != null)
                    return Value(retained, value.GetType().FullName);
                data = Wire.Obj(
                    "fields", new[] { new object[] {
                        null,
                        Wire.Obj("issue",
                                 Issue("native_resource_budget_exhausted",
                                       "The acquired " + value.GetType().FullName +
                                           " reference could not be retained within this operation's resource budget."))
                    } });
            }

            var result = new Dictionary<string, object>(3) {
                { "nativeType", type ?? (value == null ? "VARIANT.NULL" : value.GetType().FullName) },
                { "data", data }
            };
            if (metadata != null && metadata.Length != 0)
                result["metadata"] = metadata;
            return result;
        }

        static bool HasGap(object value)
        {
            // Called only on Value's normalized containers. Avoid allocating
            // enumerators and dictionary Values views for every scalar field.
            var record = value as Dictionary<string, object>;
            if (record != null)
            {
                foreach (var field in record)
                    if (field.Key == "issue" || HasGap(field.Value)) return true;
                return false;
            }
            var items = value as object[];
            if (items != null)
            {
                foreach (var item in items) if (HasGap(item)) return true;
                return false;
            }
            var other = value as IDictionary<string, object>;
            if (other != null) return other.ContainsKey("issue") || other.Values.Any(HasGap);
            return value is IEnumerable && !(value is string) && ((IEnumerable)value).Cast<object>().Any(HasGap);
        }

        internal static Dictionary<string, object> Issue(string reason, string detail = null, object status = null,
                                                         object continuation = null,
                                                         Func<object, NativeObservationReference> opaque = null)
        {
            var result = Wire.Obj("reason", reason);
            if (detail != null)
                result["detail"] = detail;
            if (status != null)
                result["nativeStatus"] = Value(status, opaque: opaque);
            if (continuation != null)
                result["continuation"] = Value(continuation, opaque: opaque);
            return result;
        }

        internal static Dictionary<string, object> Read(string api, bool? complete, IEnumerable<object> details = null,
                                                        IEnumerable<object> issues = null)
        {
            return Wire.Obj("api", api, "complete", complete, "details",
                            details == null ? new object[0] : details.ToArray(), "issues",
                            issues == null ? new object[0] : issues.ToArray());
        }

        static string State(string state)
        {
            if (state == "notProbed")
                return "not_read";
            if (state == "truncated" || state == "partial")
                return "error";
            return new[] { "value", "absent", "unsupported", "not_read", "error", "timeout", "unavailable", "redacted" }
                           .Contains(state)
                       ? state
                       : "error";
        }

        static object StatusEvidence(Dictionary<string, object> status, string state, string detail)
        {
            if (status == null)
                return null;
            var distinct = new Dictionary<string, object>(status);
            object value;
            if (distinct.TryGetValue("state", out value) && Equals(value, state))
                distinct.Remove("state");
            if (distinct.TryGetValue("detail", out value) && Equals(value, detail))
                distinct.Remove("detail");
            // Ordinary pattern absence is an explicit state, not a failed
            // native transaction. Its managed sentinel's HRESULT is synthetic.
            if ((state == "unsupported" || state == "absent") &&
                distinct.TryGetValue("nativeError", out value))
            {
                var error = value as Dictionary<string, object>;
                object type;
                if (error != null && error.TryGetValue("type", out type) &&
                    Equals(type, typeof(NativeFieldUnavailable).FullName))
                    distinct.Remove("nativeError");
            }
            return distinct.Count == 0 ? null : distinct;
        }

        internal static Dictionary<string, object> Property(string name, object payload, bool hasPayload,
                                                            object status = null, string space = "windows.uia",
                                                            Func<object, NativeObservationReference> opaque = null)
        {
            var nativeStatus = status as Dictionary<string, object>;
            var annotated = payload as NativeObservationValue;
            string api = annotated == null || annotated.Api == null ? "IUIAutomation" : annotated.Api;
            if (nativeStatus != null && nativeStatus.ContainsKey("nativeReadSource"))
                api = (string)nativeStatus["nativeReadSource"];
            string state =
                nativeStatus != null && nativeStatus.ContainsKey("state") ? (string)nativeStatus["state"] : "value";
            var result = new Dictionary<string, object>(4) {
                { "key", new object[] { space, name } },
                { "value", hasPayload ? Value(payload, opaque: opaque) : null },
                { "state", hasPayload ? "value" : State(state) }
            };
            if (nativeStatus != null)
            {
                object continuation = null;
                if (nativeStatus.ContainsKey("textRef"))
                    continuation = nativeStatus;
                string detail = nativeStatus.ContainsKey("detail") ? nativeStatus["detail"] as string : null;
                var evidence = StatusEvidence(nativeStatus, hasPayload ? "truncated" : State(state), detail);
                // A successfully queried absent pattern is already preserved
                // by state=unsupported. Its synthetic explanatory sentence is
                // not a second native failure. Keep every distinct provider
                // status, source, continuation and actual error unchanged.
                bool ordinaryAbsence = !hasPayload && state == "unsupported" && evidence == null &&
                    continuation == null && api == "IUIAutomation" &&
                    (String.IsNullOrEmpty(detail) || detail == "UIA does not expose the required pattern");
                if (!ordinaryAbsence)
                    result["read"] = Read(api, false, null,
                        new[] { Issue(state, detail, evidence, continuation, opaque) });
            }
            else if (annotated != null && annotated.Api != null)
                result["read"] = Read(api, hasPayload);
            if (hasPayload && HasGap(result["value"]) && nativeStatus == null)
                result["read"] = Read(api, false, null, new[] { Issue("native_resource_budget_exhausted") });
            return result;
        }

        static Dictionary<string, object> Relation(Dictionary<string, object> edge,
                                                   Func<object, NativeObservationReference> opaque)
        {
            string state = (string)edge["state"];
            bool payload = state == "complete" || state == "partial" || state == "absent";
            var result = Property(
                (string)edge["property"],
                Wire.Array(edge["targets"]).Cast<string>().Select(id => new NativeObservationReference(id)).ToArray(),
                payload,
                payload ? null : Wire.Obj("state", state, "detail", edge.ContainsKey("detail") ? edge["detail"] : null),
                opaque: opaque);
            var details = new List<object> { Pair("relation", true) };
            foreach (string key in new[] { "certainty", "state", "offset", "total", "cursor", "detail",
                                           "membershipObservedAt", "memberIssues" }

            )
                if (edge.ContainsKey(key))
                    details.Add(new object[] { key, Value(edge[key], opaque: opaque) });
            result["read"] =
                Read("IUIAutomation.RawView", state == "complete" || state == "absent", details,
                     state == "complete" || state == "absent"
                         ? null
                         : new[] { Issue(state, edge.ContainsKey("detail") ? edge["detail"] as string : null,
                                         edge.ContainsKey("nativeStatus") ? StatusEvidence(
                                             edge["nativeStatus"] as Dictionary<string, object>, state,
                                             edge.ContainsKey("detail") ? edge["detail"] as string : null) : null,
                                         edge.ContainsKey("cursor") ? edge : null, opaque) });
            return result;
        }

        static Dictionary<string, object> Node(string id, object[] properties = null)
        {
            return Wire.Obj("id", id, "source", "windows.uia", "kind", "element", "nativeType", "IUIAutomationElement",
                            "properties", properties);
        }

        static void References(object data, Action<string> declare, int depth, ref int maximumDepth)
        {
            if (depth > maximumDepth)
                maximumDepth = depth;
            var record = data as Dictionary<string, object>;
            if (record != null)
            {
                object id;
                if (record.TryGetValue("ref", out id))
                    declare((string)id);
                foreach (var field in record)
                    References(field.Value, declare, depth + 1, ref maximumDepth);
            }
            else if (data is object[])
            {
                foreach (object item in (object[])data)
                    References(item, declare, depth + 1, ref maximumDepth);
            }
            else if (data is IDictionary<string, object>)
            {
                var other = (IDictionary<string, object>)data;
                object id;
                if (other.TryGetValue("ref", out id)) declare((string)id);
                foreach (var item in other.Values)
                    References(item, declare, depth + 1, ref maximumDepth);
            }
            else if (data is IEnumerable && !(data is string))
                foreach (object item in (IEnumerable)data)
                    References(item, declare, depth + 1, ref maximumDepth);
        }

        static int References(object data, Action<string> declare)
        {
            int depth = 0;
            References(data, declare, 1, ref depth);
            return depth;
        }

        static int WireBytes(object value)
        {
            return Encoding.UTF8.GetByteCount(Wire.Json(value));
        }

        // One collector owns this writer. Only join the known wire containers:
        // Framework JSON still owns escaping, floating point and special values.
        // Reuse quoted tokens within this observation, never a provider record.
        internal sealed class RowEncoder
        {
            readonly System.Web.Script.Serialization.JavaScriptSerializer serializer = Wire.Serializer();
            readonly Dictionary<string, string> quoted = new Dictionary<string, string>(StringComparer.Ordinal);
            readonly Dictionary<int, string> markers = new Dictionary<int, string>();
            readonly StringBuilder output = new StringBuilder(2048);

            string Quote(string value)
            {
                if (value.Length > 128) return serializer.Serialize(value);
                string encoded;
                if (quoted.TryGetValue(value, out encoded)) return encoded;
                encoded = serializer.Serialize(value);
                if (quoted.Count < 1024) quoted.Add(value, encoded);
                return encoded;
            }

            bool Append(object value, int depth)
            {
                // Delegate deep/cyclic input to the original whole-record
                // serializer, with its own combined recursion and size checks.
                if (depth >= 64 || output.Length > Wire.MaxJsonLength) return false;
                if (value == null) output.Append("null");
                else if (value is string) output.Append(Quote((string)value));
                else if (value is bool) output.Append((bool)value ? "true" : "false");
                else if (value is int) output.Append(((int)value).ToString(System.Globalization.CultureInfo.InvariantCulture));
                else if (value.GetType() == typeof(Dictionary<string, object>))
                {
                    var record = (Dictionary<string, object>)value;
                    object index;
                    if (record.Count == 1 && record.TryGetValue("property", out index) && index is int &&
                        record.Comparer == EqualityComparer<string>.Default)
                    {
                        string fragment;
                        if (!markers.TryGetValue((int)index, out fragment))
                            markers.Add((int)index, fragment = serializer.Serialize(record));
                        output.Append(fragment);
                        return true;
                    }
                    output.Append('{');
                    bool first = true;
                    foreach (var field in record)
                    {
                        if (field.Key == "__type") return false;
                        if (!first) output.Append(',');
                        first = false;
                        output.Append(Quote(field.Key)).Append(':');
                        if (!Append(field.Value, depth + 1)) return false;
                    }
                    output.Append('}');
                }
                else if (value is object[] || value.GetType() == typeof(List<object>))
                {
                    var items = (IList<object>)value;
                    output.Append('[');
                    for (int i = 0; i < items.Count; i++)
                    {
                        if (i != 0) output.Append(',');
                        if (!Append(items[i], depth + 1)) return false;
                    }
                    output.Append(']');
                }
                else if (value.GetType().IsPrimitive || value is decimal)
                    output.Append(serializer.Serialize(value));
                else return false;
                return true;
            }

            internal string Encode(object record)
            {
                output.Clear();
                return Append(record, 0) && output.Length <= Wire.MaxJsonLength
                    ? output.ToString() : serializer.Serialize(record);
            }
        }

        // Two recent samples cover alternating controls in the same collection.
        // Only equal raw facts, including ordered field data, annotations and
        // status, share a record. Native references still require admission.
        sealed class Projection
        {
            sealed class Slot
            {
                internal bool Present;
                internal object Payload, Status;
                internal Dictionary<string, object> Record;
                internal Slot Alternate;
            }

            Slot actionsSlot;
            readonly Dictionary<string, Slot> fields = new Dictionary<string, Slot>();
            readonly Dictionary<string, Slot> relations = new Dictionary<string, Slot>();

            static bool Same(object a, object b, bool edge = false)
            {
                if (a == null || a is string || a is int || a is bool) return Equals(a, b);
                var typed = a as NativeObservationValue;
                if (typed != null)
                {
                    if (!(typed.Data is int || typed.Data is string || typed.Data is bool)) return false;
                    var prior = b as NativeObservationValue;
                    return prior != null && typed.Type == prior.Type && typed.Api == prior.Api &&
                        Same(typed.Data, prior.Data) && Same(typed.Metadata, prior.Metadata);
                }
                if (a is object[] || a.GetType() == typeof(List<object>))
                {
                    if (b == null || a.GetType() != b.GetType()) return false;
                    var left = (IList<object>)a;
                    var previous = (IList<object>)b;
                    if (left.Count != previous.Count) return false;
                    for (int i = 0; i < left.Count; i++)
                        if (!Same(left[i], previous[i])) return false;
                    return true;
                }
                var x = a as Dictionary<string, object>;
                var y = b as Dictionary<string, object>;
                if (x == null || y == null || x.Count != y.Count) return false;
                // Ordered records become ordered field arrays on the wire.
                var right = y.GetEnumerator();
                foreach (var pair in x)
                {
                    if (!right.MoveNext() || pair.Key != right.Current.Key) return false;
                    if (edge && (pair.Key == "source" || pair.Key == "targets")) continue;
                    if (!Same(pair.Value, right.Current.Value)) return false;
                }
                return true;
            }

            internal object Field(string name, object payload, bool present, object status,
                                  Func<object, NativeObservationReference> opaque)
            {
                Slot slot;
                fields.TryGetValue(name, out slot);
                for (var candidate = slot; candidate != null; candidate = candidate.Alternate)
                    if (present == candidate.Present && Same(payload, candidate.Payload) && Same(status, candidate.Status))
                        return candidate.Record;
                if (slot != null) slot.Alternate = null;
                var record = Property(name, payload, present, status, opaque: opaque);
                fields[name] = new Slot {
                    Present = present, Payload = payload, Status = status, Record = record, Alternate = slot
                };
                return record;
            }

            internal object Actions(Dictionary<string, object> actions, Func<object, NativeObservationReference> opaque)
            {
                for (var slot = actionsSlot; slot != null; slot = slot.Alternate)
                    if (Same(actions, slot.Payload)) return slot.Record;
                var catalogue = Property("actions", actions["items"], true, null, "toolkit", opaque);
                catalogue["read"] = Read(
                    "IUIAutomation.GetSupportedPatterns", Equals(actions["state"], "complete"),
                    actions.Where(p => p.Key != "items" && p.Key != "nativeStatus").Select(p => Pair(p.Key, p.Value)),
                    Equals(actions["state"], "complete")
                        ? null
                        : new[] { Issue(Convert.ToString(actions["state"]),
                                        actions.ContainsKey("detail") ? actions["detail"] as string : null, actions,
                                        opaque: opaque) });
                if (actionsSlot != null) actionsSlot.Alternate = null;
                actionsSlot = new Slot { Payload = actions, Record = catalogue, Alternate = actionsSlot };
                return catalogue;
            }

            internal object Edge(Dictionary<string, object> edge, Func<object, NativeObservationReference> opaque)
            {
                var targets = edge["targets"] as string[];
                if (targets == null || targets.Length != 0) return Relation(edge, opaque);
                string name = (string)edge["property"];
                Slot slot;
                if (relations.TryGetValue(name, out slot) && Same(edge, slot.Payload, edge: true))
                    return slot.Record;
                var record = Relation(edge, opaque);
                relations[name] = new Slot { Payload = edge, Record = record };
                return record;
            }
        }

        sealed class SharedEvidence<T>
        {
            internal object Value;
            internal int Bytes;
            internal long Savings;
            internal T First;
            internal List<T> Owners;
        }

        sealed class EvidencePool<T>
        {
            readonly Dictionary<object, SharedEvidence<T>> entries =
                new Dictionary<object, SharedEvidence<T>>(new PropertyEvidenceComparer());
            readonly Dictionary<Dictionary<string, object>, SharedEvidence<T>> known =
                new Dictionary<Dictionary<string, object>, SharedEvidence<T>>();

            internal void Collect(Dictionary<string, object> value, T owner)
            {
                SharedEvidence<T> entry;
                if (!known.TryGetValue(value, out entry))
                {
                    if (!entries.TryGetValue(value, out entry))
                    {
                        entry = new SharedEvidence<T> { Value = value, First = owner };
                        entries.Add(value, entry);
                        known.Add(value, entry);
                        return;
                    }
                    known.Add(value, entry);
                }
                if (entry.Owners == null) entry.Owners = new List<T> { entry.First };
                entry.Owners.Add(owner);
            }

            internal IEnumerable<SharedEvidence<T>> Select(int markerBytes)
            {
                var serializer = Wire.Serializer();
                var candidates = new List<SharedEvidence<T>>();
                foreach (var entry in entries.Values)
                {
                    if (entry.Owners == null) continue;
                    // Reference-bearing records must remain inline so admission
                    // can charge the full dependency closure for every node.
                    bool reference = false;
                    References(entry.Value, id => reference = true);
                    if (reference) continue;
                    entry.Bytes = Encoding.UTF8.GetByteCount(serializer.Serialize(entry.Value));
                    entry.Savings = (long)(entry.Bytes - markerBytes) * entry.Owners.Count - entry.Bytes;
                    if (entry.Savings > 0) candidates.Add(entry);
                }
                // The whole table is charged before admitting nodes. Keep the
                // same bound for each pool so a large record cannot evict a root.
                int bytes = 0;
                foreach (var entry in candidates.OrderByDescending(item => item.Savings))
                {
                    if (bytes + entry.Bytes + 1 > WireBudget / 8) continue;
                    bytes += entry.Bytes + 1;
                    yield return entry;
                }
            }
        }

        // Read records are immutable evidence. A dense UIA tree often repeats
        // the same complete record thousands of times, especially unsupported
        // relations. Share exact records without discarding any field/status.
        internal static void CompactReadMetadata(Dictionary<string, object> graph,
                                                  IEnumerable<Dictionary<string, object>> nodes)
        {
            var repeated = new EvidencePool<Dictionary<string, object>>();
            Action<Dictionary<string, object>> collect = owner =>
            {
                object raw;
                if (!owner.TryGetValue("read", out raw))
                    return;
                var read = raw as Dictionary<string, object>;
                if (read == null || read.ContainsKey("metadataRead"))
                    return;
                repeated.Collect(read, owner);
            };
            foreach (var node in nodes)
            {
                collect(node);
                if (node["properties"] != null)
                    foreach (var property in node["properties"] as IEnumerable<object> ?? Wire.Array(node["properties"]))
                        collect(Wire.Object(property));
            }
            var values = new List<object>();
            foreach (var entry in repeated.Select(24))
            {
                var marker = Wire.Obj("metadataRead", values.Count);
                values.Add(entry.Value);
                foreach (var owner in entry.Owners)
                    owner["read"] = marker;
            }
            if (values.Count != 0)
                graph["readMetadata"] = values;
        }

        internal static Dictionary<string, object> PropertyRecord(object value, object[] propertyPool)
        {
            var marker = value as Dictionary<string, object>;
            if (marker != null && marker.Count == 1 && marker.ContainsKey("property"))
                return Wire.Object(propertyPool[(int)marker["property"]]);
            return Wire.Object(value);
        }

        // Repeated, reference-free property records are immutable observation
        // evidence. Pool exact records, not inferred control defaults. Native
        // object relationships remain inline for declaration-closure admission.
        sealed class PropertyEvidenceComparer : IEqualityComparer<object>
        {
            public new bool Equals(object left, object right)
            {
                if (ReferenceEquals(left, right)) return true;
                if (left == null || right == null) return false;
                var a = left as IDictionary<string, object>;
                var b = right as IDictionary<string, object>;
                if (a != null || b != null)
                {
                    if (a == null || b == null || a.Count != b.Count) return false;
                    foreach (var pair in a)
                    {
                        object value;
                        if (!b.TryGetValue(pair.Key, out value) || !Equals(pair.Value, value)) return false;
                    }
                    return true;
                }
                var x = left as IList;
                var y = right as IList;
                if (x != null || y != null)
                {
                    if (x == null || y == null || x.Count != y.Count) return false;
                    for (int i = 0; i < x.Count; i++) if (!Equals(x[i], y[i])) return false;
                    return true;
                }
                return left.Equals(right);
            }

            public int GetHashCode(object value)
            {
                if (value == null) return 0;
                if (value is Dictionary<string, object>)
                {
                    var map = (Dictionary<string, object>)value;
                    int hash = map.Count;
                    foreach (var pair in map)
                        hash = unchecked(hash + StringComparer.Ordinal.GetHashCode(pair.Key) * 397 + GetHashCode(pair.Value));
                    return hash;
                }
                var record = value as IDictionary<string, object>;
                if (record != null)
                {
                    int hash = record.Count;
                    foreach (var pair in record)
                        hash = unchecked(hash + StringComparer.Ordinal.GetHashCode(pair.Key) * 397 + GetHashCode(pair.Value));
                    return hash;
                }
                var list = value as IList;
                if (list == null) return value.GetHashCode();
                int ordered = 17;
                for (int i = 0; i < list.Count; i++) ordered = unchecked(ordered * 31 + GetHashCode(list[i]));
                return ordered;
            }
        }

        internal static void CompactProperties(Dictionary<string, object> graph,
                                                 IEnumerable<Dictionary<string, object>> nodes)
        {
            var repeated = new EvidencePool<KeyValuePair<object[], int>>();
            foreach (var node in nodes)
            {
                if (node["properties"] == null) continue;
                var properties = Wire.Array(node["properties"]);
                node["properties"] = properties;
                for (int i = 0; i < properties.Length; i++)
                {
                    var property = properties[i] as Dictionary<string, object>;
                    if (property == null) continue;
                    repeated.Collect(property, new KeyValuePair<object[], int>(properties, i));
                }
            }
            var pool = new List<object>();
            foreach (var entry in repeated.Select(20))
            {
                var marker = Wire.Obj("property", pool.Count);
                pool.Add(entry.Value);
                foreach (var owner in entry.Owners)
                    owner.Key[owner.Value] = marker;
            }
            if (pool.Count != 0) graph["propertyPool"] = pool;
        }

        // Serialize an admitted node once for both the byte budget and the
        // worker's terminal JSON. Its record remains available to native callers.
        internal sealed class Publication
        {
            const string NodeSlot = "\"nodes\":null";
            readonly Dictionary<string, object> graph;
            readonly string[] nodes;
            readonly bool shallow;
            readonly Func<string, string, string> compact;

            internal Publication(Dictionary<string, object> graph, string[] nodes, bool shallow)
            {
                this.graph = graph;
                this.nodes = nodes;
                this.shallow = shallow;
            }

            internal Dictionary<string, object> Graph { get { return graph; } }
            internal string[] Fragments { get { return shallow ? nodes : null; } }

            internal Publication(Dictionary<string, object> graph, string[] nodes, Func<string, string, string> compact)
                : this(graph, nodes, true)
            {
                this.compact = compact;
            }

            internal string Reply(Dictionary<string, object> response)
            {
                // The original serializer also checks the combined depth.
                if (!shallow)
                    return Wire.Json(response);
                var header = new Dictionary<string, object>(graph);
                header["nodes"] = null;
                var envelope = new Dictionary<string, object>(response);
                envelope["result"] = header;
                var shell = Wire.Json(envelope);
                int start = shell.IndexOf(NodeSlot, StringComparison.Ordinal);
                if (start < 0 || shell.IndexOf(NodeSlot, start + NodeSlot.Length, StringComparison.Ordinal) >= 0)
                    return Wire.Json(response);
                int end = start + NodeSlot.Length;
                int length = shell.Length - 2 + nodes.Sum(node => node.Length) + Math.Max(0, nodes.Length - 1);
                if (length > Wire.MaxJsonLength)
                    return Wire.Json(response);
                if (compact != null && length <= WireBudget)
                {
                    var delta = compact(shell.Substring(0, start) + "\"nodes\":[", "]" + shell.Substring(end));
                    if (delta != null) return delta;
                }
                var line = new StringBuilder(length);
                line.Append(shell, 0, start).Append("\"nodes\":[");
                for (int i = 0; i < nodes.Length; i++)
                {
                    if (i != 0)
                        line.Append(',');
                    line.Append(nodes[i]);
                }
                line.Append(']').Append(shell, end, shell.Length - end);
                return line.ToString();
            }
        }

        // A complete node and its reference declarations are admitted as a
        // unit. Unexpanded referenced elements retain identity, never a false
        // empty body. No admitted field, action or relation is cut mid-value.
        sealed class BoundedNodes
        {
            sealed class EncodedNode
            {
                internal readonly Dictionary<string, object> Record;
                internal readonly string Json;
                internal readonly int Bytes, Depth;

                internal EncodedNode(Dictionary<string, object> record, int depth, RowEncoder encoder)
                {
                    Record = record;
                    Json = encoder.Encode(record);
                    Bytes = Encoding.UTF8.GetByteCount(Json) + 1;
                    Depth = depth;
                }
            }

            sealed class StagedNode
            {
                internal readonly string Id;
                internal readonly Dictionary<string, object> Record;
                internal int Depth;

                internal StagedNode(string id, Dictionary<string, object> record)
                {
                    Id = id;
                    Record = record;
                }
            }

            readonly Dictionary<string, Dictionary<string, object>> source;
            readonly Dictionary<string, EncodedNode> kept = new Dictionary<string, EncodedNode>();
            readonly RowEncoder encoder = new RowEncoder();
            int bytes;

            internal BoundedNodes(Dictionary<string, Dictionary<string, object>> source, int bytes)
            {
                this.source = source;
                this.bytes = bytes;
            }

            internal Publication Publish(Dictionary<string, object> graph)
            {
                var nodes = new object[kept.Count];
                var fragments = new string[nodes.Length];
                int i = 0;
                bool shallow = true;
                foreach (var node in kept.Values)
                {
                    nodes[i] = node.Record;
                    fragments[i++] = node.Json;
                    // The response, observation and nodes array wrap each row.
                    shallow &= node.Depth <= Wire.JsonRecursionLimit - 3;
                }
                graph["nodes"] = nodes;
                return new Publication(graph, fragments, shallow);
            }

            internal Dictionary<string, object> Declaration(string id)
            {
                var row = source[id];
                if (!Equals(row["kind"], "element") || row["properties"] == null)
                    return row;
                var stub = new Dictionary<string, object>(row);
                stub["properties"] = null;
                stub.Remove("read");
                return stub;
            }

            internal bool AdmitNode(Dictionary<string, object> row)
            {
                return Admit(row, row, WireBudget);
            }

            internal bool AdmitIssue(object issue, int limit)
            {
                return Admit(issue, null, limit);
            }

            bool Admit(object value, Dictionary<string, object> row, int limit)
            {
                var staged = new List<StagedNode>();
                var stagedIds = new HashSet<string>();
                StagedNode first = null;
                if (row != null)
                {
                    var id = (string)row["id"];
                    first = new StagedNode(id, row);
                    staged.Add(first);
                    stagedIds.Add(id);
                }
                Action<string> dependency = id =>
                {
                    if (kept.ContainsKey(id) || !stagedIds.Add(id))
                        return;
                    staged.Add(new StagedNode(id, Declaration(id)));
                };
                int depth = References(value, dependency);
                if (first != null)
                    first.Depth = depth;
                for (int i = first == null ? 0 : 1; i < staged.Count; i++)
                    staged[i].Depth = References(staged[i].Record, dependency);

                int added = row == null ? WireBytes(value) + 1 : 0;
                var fragments = new List<KeyValuePair<string, EncodedNode>>(staged.Count);
                foreach (var entry in staged)
                {
                    EncodedNode prior;
                    kept.TryGetValue(entry.Id, out prior);
                    var fragment = prior != null && Object.ReferenceEquals(entry.Record, prior.Record)
                        ? prior
                        : new EncodedNode(entry.Record, entry.Depth, encoder);
                    fragments.Add(new KeyValuePair<string, EncodedNode>(entry.Id, fragment));
                    added += fragment.Bytes - (prior == null ? 0 : prior.Bytes);
                    if (bytes + added > limit)
                        return false;
                }
                if (bytes + added > limit)
                    return false;
                foreach (var fragment in fragments)
                    kept[fragment.Key] = fragment.Value;
                bytes += added;
                return true;
            }
        }

        static Publication Bound(
            Dictionary<string, object> graph, Dictionary<string, Dictionary<string, object>> declarations,
            IEnumerable<string> roots, IEnumerable<string> ordered, Dictionary<string, object> read)
        {
            var issues = Wire.Array(read["issues"]);
            read["issues"] = new object[0];
            var cutoff = Issue("observation_wire_budget_exhausted",
                               "The delivered native graph reached its byte budget. Some captured facts were omitted.");
            var budget = new BoundedNodes(declarations, WireBytes(graph) + WireBytes(cutoff) + 4);
            foreach (string root in roots)
            {
                var stub = budget.Declaration(root);
                if (!budget.AdmitNode(stub))
                    throw new Failure("observation_unavailable", "root declaration exceeds the observation byte budget");
            }
            var includedIssues = new List<object>();
            bool truncated = false;
            foreach (object issue in issues)
            {
                if (!budget.AdmitIssue(issue, WireBudget / 8))
                {
                    truncated = true;
                    break;
                }
                includedIssues.Add(issue);
            }
            bool omittedNodes = false;
            foreach (string id in ordered.Distinct())
            {
                var row = declarations[id];
                if (!budget.AdmitNode(row))
                {
                    omittedNodes = true;
                    break;
                }
            }
            if (truncated || omittedNodes)
            {
                includedIssues.Add(cutoff);
                read["complete"] = false;
            }
            read["issues"] = includedIssues.ToArray();
            return budget.Publish(graph);
        }

        internal static Publication Encode(
            string session, string surface, Dictionary<string, object> observed, IEnumerable<string> roots,
            IEnumerable<object> records, IEnumerable<object> edges, IEnumerable<string> unread,
            IEnumerable<string> notes, IEnumerable<string> requestedRelations, string changeToken = null,
            IDictionary<string, Dictionary<string, object>> nativeValues = null,
            IEnumerable<Dictionary<string, object>> resources = null, Func<string, object> identity = null,
            Func<object, NativeObservationReference> opaque = null, IEnumerable<object> cachedFailures = null,
            IEnumerable<string> outside = null, bool poolReadMetadata = false,
            bool poolProperties = false)
        {
            var declarations = new Dictionary<string, Dictionary<string, object>>();
            var projection = new Projection();
            // The protocol already supports immutable read-metadata values.
            // Query field lists describe a shared request, not per-node data.
            var metadataValues = new List<object>();
            var fieldCatalogues = new Dictionary<object, object>(new PropertyEvidenceComparer());
            string[] lastFields = null;
            object lastCatalogue = null;
            Func<string[], object> requestedFields = fields =>
            {
                if (ReferenceEquals(lastFields, fields)) return lastCatalogue;
                object reference;
                if (!fieldCatalogues.TryGetValue(fields, out reference))
                {
                    reference = Wire.Obj("metadataValue", metadataValues.Count);
                    metadataValues.Add(Value(fields));
                    fieldCatalogues.Add(fields, reference);
                }
                lastFields = fields;
                lastCatalogue = reference;
                return reference;
            };
            Action<string> declare = id =>
            {
                if (declarations.ContainsKey(id))
                    return;
                var row = Node(id);
                object nativeIdentity = identity == null ? null : identity(id);
                if (nativeIdentity != null)
                    row["identity"] = Value(nativeIdentity, opaque: opaque);
                declarations.Add(id, row);
            };
            foreach (string root in roots)
                declare(root);
            foreach (string id in unread)
                declare(id);
            if (outside != null)
                foreach (string id in outside)
                {
                    declare(id);
                    declarations[id]["read"] = Read("IUIAutomation.RawView", false, null,
                        new[] { Issue("outside_window_scope", "The native object belongs to another window.") });
                }
            foreach (object raw in records)
            {
                var row = Wire.Object(raw);
                string id = (string)row["node"];
                declare(id);
                var values = Wire.Object(row["values"]);
                var statuses = Wire.Object(row["fieldStatus"]);
                var fields = row["requestedFields"] as string[] ?? Wire.Array(row["requestedFields"]).Cast<string>().ToArray();
                var properties = new List<object>();
                foreach (string field in fields.Concat(values.Keys).Concat(statuses.Keys).Distinct())
                {
                    object payload = null, status = null;
                    bool has = values.TryGetValue(field, out payload);
                    statuses.TryGetValue(field, out status);
                    Dictionary<string, object> exact;
                    if (has && nativeValues != null && nativeValues.TryGetValue(id, out exact) &&
                        exact.ContainsKey(field))
                        payload = exact[field];
                    properties.Add(projection.Field(field, payload, has, status, opaque));
                }

                properties.Add(projection.Actions(Wire.Object(row["actions"]), opaque));
                declarations[id]["properties"] = properties;
                declarations[id]["read"] =
                    Read("IUIAutomation.RawView", statuses.Count == 0,
                        new[] { new object[] { "requested_fields", requestedFields(fields) } });
            }

            foreach (object raw in edges)
            {
                var edge = Wire.Object(raw);
                string source = (string)edge["source"];
                declare(source);
                foreach (string target in Wire.Array(edge["targets"]))
                    declare(target);
                var properties = declarations[source]["properties"] as List<object>;
                if (properties == null)
                {
                    properties = new List<object>();
                    declarations[source]["properties"] = properties;
                }

                properties.Add(projection.Edge(edge, opaque));
            }

            var details =
                new List<object> { Pair("surface", surface), Pair("observation_id", observed["id"]),
                                   Pair("requested_relations", requestedRelations.ToArray()), Pair("view", "raw") };
            if (changeToken != null)
                details.Add(Pair("change_token", changeToken));
            var issues = notes.Select(note => (object)Issue(note)).ToList();
            if (cachedFailures != null)
                foreach (var status in cachedFailures)
                    issues.Add(Issue(
                        "cached_property_decode_failed",
                        "A cached property read failed; its original result and the existing current-property fallback are preserved.",
                        status, opaque: opaque));
            var read = Read("IUIAutomation.RawView", issues.Count == 0 && !unread.Any(), details, issues);
            read["intervalNs"] = new[] { (long)(Convert.ToDouble(observed["startedAt"]) * 1000000),
                                         (long)(Convert.ToDouble(observed["completedAt"]) * 1000000) };
            if (resources != null)
                foreach (var resource in resources)
                    declarations.Add((string)resource["id"], resource);
            var rootIds = roots.ToArray();
            var graph = Wire.Obj("kind", "observation", "session", session, "platform", "windows", "roots", rootIds,
                                 "nodes", new object[0], "read", read, "metadataValues", metadataValues);
            if (poolReadMetadata)
                CompactReadMetadata(graph, declarations.Values);
            if (poolProperties)
                CompactProperties(graph, declarations.Values);
            // Only reference-free values entered either pool. Walk the
            // compact rows for dependencies instead of every duplicate.
            foreach (var row in declarations.Values.ToArray())
                References(row, declare);
            References(read, declare);
            return Bound(graph, declarations, rootIds, rootIds
                .Concat(records.Select(row => (string)Wire.Object(row)["node"]))
                .Concat(edges.Select(edge => (string)Wire.Object(edge)["source"]))
                .Concat(declarations.Keys), read);
        }
    }
}
