// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Web.Script.Serialization;

namespace ComputerUse.Windows
{
    internal static class ObservationRefreshTests
    {
        static void ChangedRegion()
        {
            var nodes = new Dictionary<string, string> { { "a:input:42.1", "known" } };
            if (NativeObservationAuthority.EventReference(nodes, "a", "42.1") != "known" ||
                NativeObservationAuthority.EventReference(nodes, "b", "42.1") != null)
                throw new Exception("UIA runtime identities must stay in their observed window.");
            nodes.Add("a:observation:42.1", "other");
            if (NativeObservationAuthority.EventReference(nodes, "a", "42.1") != null)
                throw new Exception("An ambiguous runtime identity cannot select a controller.");
            var source = new NativeEventSource();
            source.Record(0, "42.1");
            source.Record(1, "42.1");
            if (source.Since(0, 2) != "42.1" || source.Since(2, 2) != null)
                throw new Exception("Only new events for one retained UIA identity can route locally.");
            source.Record(2, "42.2");
            source.Record(3, "42.1");
            if (source.Since(0, 4) != null || source.Since(3, 4) != "42.1")
                throw new Exception("Mixed UIA sources require a window refresh.");
            var values = new NativeEventSource();
            values.Record(1, "counter");
            values.Record(4, "other");
            if (values.Since(1, 5) != null || values.Since(2, 5) != "other" || values.Since(5, 8) != null)
                throw new Exception("Interleaved focus events cannot extend or invalidate value evidence.");
            source.Record(4, null);
            if (source.Since(4, 5) != null)
                throw new Exception("An unknown UIA source cannot reuse the previous runtime ID.");
        }

        internal static void Run()
        {
            ChangedRegion();
            RepeatEvidence();
            GraphFragments();
            RowEncoding();
            CurrentProjections();
            AlternatingProjections();
            ParentBoundary();
            PrefetchRetry();
            OwnershipPath();
            DocumentStart();
            DocumentResponse();
            CaptureFallback();
            int probes = 0, batches = 0, failures = 0;
            var current = new object();
            object[] children = { current };
            Func<object> first = () => { probes++; return current; };
            Func<object[]> batch = () => { batches++; return children; };
            Action<Exception> failed = error => { failures++; };

            var next = NativeReadChildRoutes.Inspect(first, batch, failed, failed, preferSnapshot: true);
            if (!next.UseSnapshot || next.Cached[0] != current || probes != 0 || batches != 1)
                throw new Exception("A known branch needs only its fresh batch when the batch has members.");

            children = new object[0];
            next = NativeReadChildRoutes.Inspect(first, batch, failed, failed, preferSnapshot: true);
            if (next.UseSnapshot || next.First != current || !next.ConflictingEmptyCache ||
                NativeReadChildRoutes.Complete(true, next.ConflictingEmptyCache))
                throw new Exception("A contradictory empty batch must retain the live members as partial.");

            next = NativeReadChildRoutes.Inspect(first, () => { throw new InvalidOperationException(); },
                                                 failed, failed, preferSnapshot: true);
            if (next.UseSnapshot || next.First != current || failures != 1 || next.ConflictingEmptyCache)
                throw new Exception("A failed child batch must still use the live walker.");

            current = null;
            next = NativeReadChildRoutes.Inspect(first, batch, failed, failed, preferSnapshot: true);
            if (next.First != null || next.UseSnapshot || next.ConflictingEmptyCache || probes != 3 || batches != 3)
                throw new Exception("A branch can turn into a leaf without an event.");
            next = NativeReadChildRoutes.Inspect(first, batch, failed, failed);
            if (next.First != null || next.UseSnapshot || probes != 4 || batches != 3)
                throw new Exception("Do not batch a live leaf.");
            current = new object();
            if (NativeReadChildRoutes.UsePrefetchedChildren(new object[0]) ||
                NativeReadChildRoutes.UsePrefetchedChildren<object>(null) ||
                !NativeReadChildRoutes.UsePrefetchedChildren(new[] { current }))
                throw new Exception("An empty subtree child list must fall back to the live child route.");
            children = new[] { current };
            next = NativeReadChildRoutes.Inspect(first, batch, failed, failed);
            if (!next.UseSnapshot || next.Cached[0] != current || probes != 5 || batches != 4)
                throw new Exception("A previous leaf can gain children without an event.");
        }

        sealed class Ancestry : INativeObservationAncestry
        {
            internal int?[] Path;
            internal int Calls;
            public string Identity(object element) { return element.ToString(); }
            public IntPtr Handle(object element)
            {
                Calls++;
                return new IntPtr(Path[(int)element].Value);
            }
            public bool Inside(IntPtr handle) { return handle == new IntPtr(53); }
            public object Parent(object element)
            {
                int next = (int)element + 1;
                return next < Path.Length ? (object)next : null;
            }
            public bool Desktop(object element) { return false; }
        }

        static void OwnershipPath()
        {
            var request = new Request(System.Threading.CancellationToken.None, 5000);
            var tree = new Ancestry { Path = new int?[] { 0, 0, 53 } };
            IntPtr nearest = IntPtr.Zero;
            var result = NativeObservationOwnership.Read(0, tree, request, handle => nearest = handle);
            if (!result.Confirmed || nearest != new IntPtr(53) || tree.Calls != 3)
                throw new Exception("Live ownership already visited the nearest host.");
            var deep = new int?[65];
            for (int i = 0; i < 64; i++) deep[i] = 0;
            deep[64] = 53;
            foreach (var path in new[] { new int?[] { 72, 53 }, new int?[] { null, 53 }, deep })
            {
                tree.Path = path;
                nearest = IntPtr.Zero;
                result = NativeObservationOwnership.Read(0, tree, request, handle => nearest = handle);
                if (!result.Confirmed || nearest != IntPtr.Zero)
                    throw new Exception("A hosted, incomplete or deeper path needs the independent host query.");
            }
            tree.Path = new int?[] { 0 };
            result = NativeObservationOwnership.Read(0, tree, request, handle => nearest = handle);
            if (result.Confirmed || nearest != IntPtr.Zero)
                throw new Exception("Previous ownership must never authorize a later input.");
        }

        static void DocumentStart()
        {
            int probes = 0;
            Func<bool> detached = () => { probes++; return true; };
            if (NativeDocumentStart.Next(10, 500, 2000, 10000, detached) <= 0 ||
                NativeDocumentStart.Next(10, 500, 4499, 10000, detached) != 1 ||
                NativeDocumentStart.Next(10, 500, 4500, 10000, detached) != 0)
                throw new Exception("A detached new document needs the remaining startup interval only once.");
            if (NativeDocumentStart.Next(10, 5000, 5020, 10000, detached) != 0 ||
                NativeDocumentStart.Next(10, 500, 2000, 2500, detached) != 0 ||
                NativeDocumentStart.Next(10, 500, 2000, 10000, () => false) != 0 || probes != 2)
                throw new Exception("Do not delay old processes, attached views or a short dispatch budget.");
        }

        static void DocumentResponse()
        {
            Func<bool> hidden = () => true;
            if (NativeDocumentStart.Response(100, 600, 5000, hidden) != 40 ||
                NativeDocumentStart.Response(100, 1599, 5000, hidden) != 1 ||
                NativeDocumentStart.Response(100, 1600, 5000, hidden) != 0)
                throw new Exception("A detached click gets one throttled timer interval on its original clock.");
            if (NativeDocumentStart.Response(100, 600, 5000, () => false) != 0 ||
                NativeDocumentStart.Response(100, 600, 1600, hidden) != 0 ||
                NativeDocumentStart.Response(0, 600, 5000, hidden) != 0)
                throw new Exception("An attached page, tight budget or missing write cannot start an extra delay.");
        }

        sealed class CaptureProcess : INativeWorkerProcess
        {
            internal bool Stopped, Reject, WrongId, Fatal;
            long id;
            public bool ExitConfirmed { get { return Stopped; } }
            public void Send(object value) { id = (long)Wire.Object(value)["id"]; }
            public string Poll(int ms)
            {
                var response = Wire.Obj("id", WrongId ? id + 1 : id);
                if (Reject || Fatal) response["error"] = "window unavailable";
                if (Reject) response["noCaptureItem"] = true;
                return Wire.Json(response);
            }
            public bool Stop(int grace = 0) { return Stopped = true; }
            public void Dispose() { }
        }

        static void CaptureFallback()
        {
            int starts = 0;
            var request = new Request(System.Threading.CancellationToken.None, 5000);
            var process = new CaptureProcess { Reject = true };
            using (var helper = new NativeCaptureWorker(() => { starts++; return process; }))
            {
                Action<string> expectFailure = route => {
                    try { helper.Exchange(Wire.Obj("route", route), request, 100); }
                    catch (Failure error) { if (error.Code == "observation_unavailable") return; throw; }
                    throw new Exception("An unavailable window must still report the route failure.");
                };
                expectFailure("wgc");
                if (process.Stopped) throw new Exception("A rejected window created no capture item or session.");
                process.Reject = false;
                helper.Exchange(Wire.Obj("route", "print"), request, 100);
                if (starts != 1) throw new Exception("PrintWindow should reuse the same healthy worker.");
                process.Fatal = true;
                expectFailure("wgc");
                if (!process.Stopped) throw new Exception("An unclassified worker error requires cleanup.");
                process = new CaptureProcess { Reject = true, WrongId = true };
                expectFailure("wgc");
                if (!process.Stopped) throw new Exception("Do not reuse a helper after a response mismatch.");
                process = new CaptureProcess { Reject = true };
                expectFailure("print");
                if (!process.Stopped) throw new Exception("The exemption belongs to WGC item creation only.");
            }
        }

        static void CurrentProjections()
        {
            var fields = new[] { "checked", "unavailable", "title", "typed", "detail", "payload" };
            var rows = new List<object>();
            var edges = new List<object>();
            var exact = new Dictionary<string, Dictionary<string, object>>();
            foreach (string id in new[] { "a", "b", "c" })
            {
                var values = Wire.Obj("checked", id != "c", "title", id, "typed", "same");
                if (id == "c") values["payload"] = null;
                var statuses = Wire.Obj("unavailable", Wire.Obj("state", "unsupported", "detail", ""),
                                        "detail", Wire.Obj("state", "error", "detail", id));
                rows.Add(Wire.Obj("node", id, "requestedFields", fields, "values", values, "fieldStatus", statuses,
                                  "actions", Wire.Obj("items", new string[0], "state", "complete")));
                exact[id] = Wire.Obj("typed", new NativeObservationValue("native." + id, "same"));
                edges.Add(Wire.Obj("source", id, "targets", id == "c" ? new[] { "child" } : new string[0],
                                   "property", "RawViewChildren", "state", "complete", "certainty", "confirmed",
                                   "total", id == "c" ? 1 : 0));
            }
            var graph = NativeObservationGraph.Encode(
                "s", "window", Wire.Obj("id", "read", "startedAt", 1, "completedAt", 2), new[] { "a" },
                rows, edges, new string[0], new string[0], new[] { "RawViewChildren" }, nativeValues: exact);
            var data = new Dictionary<string, object[]>();
            foreach (var raw in Wire.Array(graph.Graph["nodes"]))
            {
                var row = Wire.Object(raw);
                data[(string)row["id"]] = row["properties"] == null ? null : Wire.Array(row["properties"]);
            }
            if (data["child"] != null || !Wire.Json(data["c"][7]).Contains("child"))
                throw new Exception("A newly exposed child must keep its exact reference and declaration.");
            foreach (int i in new[] { 0, 1, 7 })
                if (!ReferenceEquals(data["a"][i], data["b"][i]))
                    throw new Exception("Equal field or empty relation rebuilt its evidence.");
            foreach (int i in new[] { 0, 2, 3, 4, 5, 7 })
                if (Wire.Json(data["b"][i]) == Wire.Json(data["c"][i]))
                    throw new Exception("A changed value, annotation, issue or relation reused old evidence: " + i);
        }

        static void AlternatingProjections()
        {
            var rows = new List<object>();
            var expected = new List<object>();
            var names = new[] { "role", "link" };
            for (int i = 0; i < 6; i++)
            {
                string name = i == 1 ? "b" : "a";
                var role = new NativeObservationValue("UIA.ControlType", i == 1 ? 50020 : 50000,
                    NativeObservationGraph.Pair("enum_name", i == 3 ? "other" : name));
                if (i == 4) role.Api = "other";
                var target = new NativeObservationReference("target" + i);
                var action = Wire.Obj("name", name, "description", i == 5 ? "changed" : name);
                var actions = Wire.Obj("state", "complete", "items", new List<object> { action }, "total", 1);
                rows.Add(Wire.Obj("node", "n" + i, "requestedFields", names, "fieldStatus", Wire.Obj(),
                    "values", Wire.Obj("role", role, "link", target), "actions", actions));
                expected.Add(NativeObservationGraph.Property("role", role, true));
            }
            var result = NativeObservationGraph.Encode("session", "window",
                Wire.Obj("id", "read", "startedAt", 1, "completedAt", 2), new[] { "n0" },
                rows, new object[0], new string[0], new string[0], new string[0]);
            var observed = new Dictionary<string, object[]>();
            foreach (var row in Wire.Array(result.Graph["nodes"]))
            {
                var node = Wire.Object(row);
                if (node["properties"] != null) observed[(string)node["id"]] = Wire.Array(node["properties"]);
            }
            for (int i = 0; i < rows.Count; i++)
            {
                var props = observed["n" + i];
                if (Wire.Json(props[0]) != Wire.Json(expected[i]) || !Wire.Json(props[1]).Contains("target" + i))
                    throw new Exception("Typed projection changed an annotation or a resource reference.");
                if (Wire.Json(props[2]).Contains("changed") != (i == 5))
                    throw new Exception("An action must preserve its current description.");
            }
            if (!ReferenceEquals(observed["n0"][0], observed["n2"][0]) ||
                !ReferenceEquals(observed["n0"][2], observed["n2"][2]))
                throw new Exception("Repeated roles and actions in alternating controls rebuilt their evidence.");
        }

        static void RepeatEvidence()
        {
            var graph = Wire.Obj();
            var rows = new List<Dictionary<string, object>>();
            for (int i = 0; i < 64; i++)
            {
                var repeated = Wire.Obj("api", "IUIAutomation.RawView", "complete", false, "issues",
                                        new[] { Wire.Obj("reason", "unsupported", "detail", "no provider") });
                var property = Wire.Obj("read", repeated, "key", new[] { "windows.uia", "Label" });
                var local = Wire.Obj("read", Wire.Obj("detail", i, "complete", true));
                var foreign = Wire.Obj("read", Wire.Obj("complete", true, "api", "IUIAutomation.RawView",
                                                        "nested", new[] { Wire.Obj("ref", "associated") }));
                rows.Add(Wire.Obj("properties", new object[] { property, local, foreign }));
            }
            JavaScriptSerializer.Serializations = 0;
            NativeObservationGraph.CompactReadMetadata(graph, rows);
            if (JavaScriptSerializer.Serializations > 1)
                throw new Exception("Only repeated, shareable read evidence needs a wire size.");
            if (Wire.Array(graph["readMetadata"]).Length != 1)
                throw new Exception("Only the common read should be pooled.");
            NativeObservationGraph.CompactProperties(graph, rows);
            var pool = Wire.Array(graph["propertyPool"]);
            if (pool.Length != 1) throw new Exception("Reference-bearing properties must stay inline.");
            var marker = Wire.Array(rows[0]["properties"])[0];
            for (int i = 0; i < rows.Count; i++)
            {
                var properties = Wire.Array(rows[i]["properties"]);
                if (!ReferenceEquals(properties[0], marker))
                    throw new Exception("A single pooled property should not allocate a new marker for each row.");
                var common = NativeObservationGraph.PropertyRecord(properties[0], pool);
                if ((int)Wire.Object(common["read"])["metadataRead"] != 0 ||
                    (int)Wire.Object(Wire.Object(properties[1])["read"])["detail"] != i ||
                    !Wire.Object(Wire.Object(properties[2])["read"]).ContainsKey("nested"))
                    throw new Exception("Pooling lost a local fact or a resource dependency.");
            }
        }

        static void GraphFragments()
        {
            string label = "a\"\\\r\n\t\0\u0085\u2028\u2029<&>'🟢";
            var fields = new[] { "Name", "Value", "Missing" };
            foreach (bool pool in new[] { true, false })
            {
                var rows = new List<object>();
                for (int i = 0; i < 16; i++)
                {
                    var payload = new object[] { i, i / 3.0, Double.Epsilon, Double.MaxValue, -0.0,
                        Double.PositiveInfinity, Double.NaN, Int64.MinValue, UInt64.MaxValue, 0.1f, 0.1m,
                        null, false, new byte[] { 0, 1, 255 }, "\ud800", label, Wire.Obj("nested", label + i) };
                    rows.Add(Wire.Obj("node", "n" + i, "requestedFields", fields,
                        "values", Wire.Obj("Name", label, "Value", payload), "fieldStatus",
                        Wire.Obj("Missing", Wire.Obj("state", "unsupported", "detail", "")),
                        "actions", Wire.Obj("items", new string[0], "state", "complete")));
                }
                var result = NativeObservationGraph.Encode("s", "window",
                    Wire.Obj("id", "read", "startedAt", 1, "completedAt", 2), new[] { "n0" },
                    rows, new object[0], new string[0], new string[0], new string[0],
                    poolReadMetadata: pool, poolProperties: pool);
                var nodes = Wire.Array(result.Graph["nodes"]);
                if (result.Fragments.Length != rows.Count) throw new Exception("Lost graph fragments.");
                for (int i = 0; i < nodes.Length; i++)
                    if (Wire.Json(nodes[i]) != result.Fragments[i])
                        throw new Exception("A graph fragment changed JSON escaping, precision or order.");
                var envelope = Wire.Obj("id", 17, "result", result.Graph);
                if (result.Reply(envelope) != Wire.Json(envelope))
                    throw new Exception("Fragment assembly must preserve the entire JSON response.");
            }
        }

        static void RowEncoding()
        {
            var encoder = new NativeObservationGraph.RowEncoder();
            var row = Wire.Obj("Name\n", "编\t辑", "requestedFields", new[] { "Name", "Value" },
                               "items", new List<object> { true, null, "编\t辑", Wire.Obj("property", 7) });
            var expected = Wire.Json(row);
            if (encoder.Encode(row) != expected) throw new Exception("Raw node encoding changed.");
            JavaScriptSerializer.Serializations = 0;
            if (encoder.Encode(row) != expected || JavaScriptSerializer.Serializations != 0)
                throw new Exception("Repeated JSON tokens should be encoded once per observation.");
            row["Name\n"] = "new";
            if (encoder.Encode(row) != Wire.Json(row)) throw new Exception("A mutable node was retained.");
            var cycle = Wire.Obj();
            cycle["value"] = cycle;
            try
            {
                encoder.Encode(cycle);
                throw new Exception("Circular input must still fail.");
            }
            catch (System.Text.Json.JsonException) { }
            if (encoder.Encode(row) != Wire.Json(row)) throw new Exception("Invalid input corrupted the next row.");
        }

        static void ParentBoundary()
        {
            if (NativeReadParentBoundary.NeedsLiveParent(50020, 50033))
                throw new Exception("Ordinary page content can reuse the prefetched Raw View parent.");
            if (!NativeReadParentBoundary.NeedsLiveParent(50020, 50003) ||
                !NativeReadParentBoundary.NeedsLiveParent(50003, 50033) ||
                !NativeReadParentBoundary.NeedsLiveParent(50011, 50009) ||
                !NativeReadParentBoundary.NeedsLiveParent(50032, 50033) ||
                !NativeReadParentBoundary.NeedsLiveParent(0, 50033))
                throw new Exception("Combo, menu and window boundaries still need the live Raw View parent.");
        }

        static void PrefetchRetry()
        {
            if (!NativeReadPrefetch.Retry(365, 3500))
                throw new Exception("A short provider timeout still leaves time to retry the whole-window cache.");
            if (NativeReadPrefetch.Retry(365, 1200) || NativeReadPrefetch.Retry(1800, 2000))
                throw new Exception("A slow or late prefetch failure must keep the per-node collection path.");
        }
    }
}
