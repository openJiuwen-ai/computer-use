// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;

namespace ComputerUse.Windows
{
    internal static class ObservationFrameTests
    {
        static Dictionary<string, object> Query(long basis)
        {
            var query = Wire.Obj("kind", "nodes", "fields", new[] { "Name" },
                                 "maxNodes", 2000, "maxDepth", 10, "observationBase", basis);
            NativeQuerySchema.Validate(query);
            return query;
        }

        static Dictionary<string, object> Parse(string json)
        {
            return Wire.Object(Wire.Serializer().DeserializeObject(json));
        }

        static string Restore(string delta, string previous, long basis)
        {
            var patch = Wire.Object(Parse(delta)["result"]);
            if (!delta.StartsWith("{\"id\":", StringComparison.Ordinal) ||
                !delta.Substring(0, 64).Contains(",\"result\":{\"base\":") ||
                !Equals(patch["kind"], "windowsObservationDelta") || Convert.ToInt64(patch["base"]) != basis)
                throw new Exception("The public delta must be identifiable without parsing full observations.");
            var source = Encoding.UTF8.GetBytes(previous);
            var literal = Convert.FromBase64String(Wire.Str(patch, "literal"));
            var output = new List<byte>();
            int consumed = 0;
            foreach (var raw in Wire.Array(patch["copies"]))
            {
                var copy = Wire.Array(raw).Cast<int>().ToArray();
                output.AddRange(literal.Skip(consumed).Take(copy[0]));
                output.AddRange(source.Skip(copy[1]).Take(copy[2]));
                consumed += copy[0];
            }
            output.AddRange(literal.Skip(consumed));
            if (Convert.ToInt32(patch["size"]) != output.Count)
                throw new Exception("The UTF-8 frame size must cover the exact public reply.");
            return Encoding.UTF8.GetString(output.ToArray());
        }

        static void WholeWindow()
        {
            var worker = new NativeWorkerRows();
            var frames = new NativeObservationFrames();
            long acknowledged = 0;
            string previous = null;
            for (int i = 0; i < 8; i++)
            {
                long publicId = 105 + 8 * i, workerId = 9 + 4 * i;
                string root = i < 3 ? "window" : "other";
                if (i == 4) worker = new NativeWorkerRows();
                if (i == 5) frames = new NativeObservationFrames();
                var parameters = Wire.Obj("query", Query(acknowledged));
                var original = parameters;
                long basis = frames.Prepare("inspect", ref parameters).Value;
                if (Convert.ToInt64(Wire.Object(original["query"])["observationBase"]) != acknowledged ||
                    Convert.ToInt64(Wire.Object(parameters["query"])["observationBase"]) != basis)
                    throw new Exception("Public and worker ids are independent.");
                var stable = Wire.Obj("id", root, "payload", new string('x', 85000), "property", 0);
                var changed = Wire.Obj("id", "child", "payload",
                    new string('s', 32000) + "新🟢" + i + new string('t', 48000));
                var rows = i % 2 == 0 ? new[] { stable, changed } : new[] { changed, stable };
                var graph = Wire.Obj("kind", "observation", "session", "session", "roots", new[] { root },
                    "nodes", rows, "propertyPool", new[] { "new pool " + i }, "timestamp", i);
                var payload = new NativeObservationGraph.Publication(graph, rows.Select(Wire.Json).ToArray(), true);
                var privateLine = worker.Encode(payload, workerId, basis).Reply(Wire.Obj("id", workerId, "result", graph));
                var delivered = Wire.Object(Parse(privateLine)["result"]);
                bool reference = Wire.Array(delivered["nodes"]).Any(row => row is int);
                if (reference != (i == 1 || i == 2 || i == 6))
                    throw new Exception("Only matching, acknowledged worker frames may reuse rows " + i);
                var publication = frames.Accept(delivered, workerId, publicId, basis);
                if (Wire.Json(delivered) != Wire.Json(graph))
                    throw new Exception("The pointer must observe the complete new graph.");
                var envelope = Wire.Obj("result", delivered, "version", 6, "session", "session", "id", publicId);
                var actual = publication.Reply(envelope);
                var expected = Wire.Json(envelope);
                if (i == 1 || i == 2 || i == 4 || i == 6)
                {
                    if (actual.Length >= expected.Length / 4)
                        throw new Exception("Exact rows and unchanged spans in edited nodes should both be reused.");
                    actual = Restore(actual, previous, acknowledged);
                }
                if (actual != expected) throw new Exception("A delta must reassemble byte-for-byte at step " + i);
                if (i == 6) continue; // A response was dropped. Do not acknowledge it.
                previous = actual;
                acknowledged = publicId;
            }
            try
            {
                frames.Accept(Wire.Obj("session", "session", "roots", new[] { "other" },
                                       "nodes", new[] { 99 }), 88, 201, 37);
                throw new Exception("A foreign or invalid worker reference must not become a public observation.");
            }
            catch (Failure failure)
            {
                if (failure.Code != "observation_unavailable") throw;
            }
        }

        static void UnchangedRows()
        {
            var frames = new NativeObservationFrames();
            var row = Wire.Obj("id", "root", "payload", new string('x', 180000) + "变🟢");
            string previous = null;
            for (int i = 1; i <= 3; i++)
            {
                var graph = Wire.Obj("session", "s", "roots", new[] { "root" },
                    "nodes", new object[] { row }, "timestamp", i);
                var envelope = Wire.Obj("id", i, "result", graph);
                // Size the full public reply before replacing the row with a worker reference.
                var fullReply = Wire.Json(envelope);
                long fullUtf16Bytes = (long)fullReply.Length * sizeof(char);
                if (i > 1) graph["nodes"] = new object[] { 0 };
                var publication = frames.Accept(graph, i, i, i - 1);
                if (Wire.Json(envelope) != fullReply)
                    throw new Exception("The worker reference did not restore the complete graph.");

                long before = GC.GetAllocatedBytesForCurrentThread();
                var wireReply = publication.Reply(envelope);
                long allocated = GC.GetAllocatedBytesForCurrentThread() - before;
                if (i > 1 && allocated >= fullUtf16Bytes)
                    throw new Exception("An unchanged frame rebuilt a complete UTF-16 observation.");
                var delivered = i == 1 ? wireReply : Restore(wireReply, previous, i - 1);
                if (delivered != fullReply) throw new Exception("A reused byte span changed the public frame.");
                previous = delivered;
            }
        }

        static void MaterializedRows()
        {
            var frames = new NativeObservationFrames();
            var rows = Enumerable.Range(0, 12).Select(i => Wire.Obj("id", "n" + i,
                "properties", new object[] { Wire.Obj("property", 3), Wire.Obj("value", "编\n辑🟢" + i),
                                             Wire.Obj("value", i / 3.0) })).ToArray();
            var graph = Parse(Wire.Json(Wire.Obj("session", "s", "roots", new[] { "n0" }, "nodes", rows)));
            var envelope = Wire.Obj("id", 1, "result", graph);
            var expected = Wire.Json(envelope);
            System.Web.Script.Serialization.JavaScriptSerializer.SerializedNodes = 0;
            var publication = frames.Accept(graph, 2, 1, 0);
            if (System.Web.Script.Serialization.JavaScriptSerializer.SerializedNodes != 0)
                throw new Exception("New rows should share an encoder instead of serializing each complete node.");
            if (publication.Reply(envelope) != expected)
                throw new Exception("Materialized rows changed the bytes of the public frame.");
            graph["nodes"] = new object[] { "invalid" };
            try
            {
                frames.Accept(graph, 3, 2, 0);
                throw new Exception("Invalid rows cannot be accepted as JSON scalars.");
            }
            catch (Failure failure)
            {
                if (failure.Code != "invalid_request") throw;
            }
        }

        internal static void Run()
        {
            var sample = Parse("{\"values\":[1,1.5,true,false,null,\"ok\"]}");
            var values = Wire.Array(sample["values"]);
            if (!values.SequenceEqual(new object[] { 1, 1.5, true, false, null, "ok" }))
                throw new Exception("Portable frame decoding must preserve JSON scalar types.");
            WholeWindow();
            UnchangedRows();
            MaterializedRows();
            Query(0);
            Query(9007199254740991L);
            foreach (var invalid in new object[] { -1, 9007199254740992L, 3.2, true, "1", null })
            {
                var query = Query(0);
                query["observationBase"] = invalid;
                try
                {
                    NativeQuerySchema.Validate(query);
                    throw new Exception("Invalid observation acknowledgement was accepted");
                }
                catch (Failure) { }
            }
        }
    }
}
