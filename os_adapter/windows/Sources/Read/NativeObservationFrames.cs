// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;

namespace ComputerUse.Windows
{
    // A worker always collects and admits the current graph. Only its private
    // wire format can refer to an identical serialized row in an acknowledged
    // reply. The current metadata/property pools are always sent in full.
    internal sealed class NativeWorkerRows
    {
        long lastId;
        string scope;
        Dictionary<string, int> rows;

        internal NativeObservationGraph.Publication Encode(
            NativeObservationGraph.Publication observation, long id, long basis)
        {
            var fragments = observation.Fragments;
            var previous = rows;
            rows = null;
            if (fragments == null || fragments.Sum(row => row.Length) > NativeObservationFrames.Limit)
                return observation;

            string current = NativeObservationFrames.Scope(observation.Graph);
            bool compare = previous != null && basis > 0 && basis == lastId && scope == current;
            var index = new Dictionary<string, int>(fragments.Length, StringComparer.Ordinal);
            string[] encoded = null;
            for (int i = 0; i < fragments.Length; i++)
            {
                var row = fragments[i];
                index[row] = i;
                int prior;
                if (compare && previous.TryGetValue(row, out prior))
                {
                    if (encoded == null) encoded = (string[])fragments.Clone();
                    encoded[i] = prior.ToString(CultureInfo.InvariantCulture);
                }
            }
            rows = index;
            scope = current;
            lastId = id;
            return encoded == null ? observation : new NativeObservationGraph.Publication(observation.Graph, encoded, true);
        }
    }

    // The supervisor owns the mapping between public and worker request ids.
    // Its one retained frame contains data only, never UIA objects or authority
    // for an input. A restart, eviction or missed acknowledgement costs a full
    // frame. Neither journal replays nor narrow reads advance this mapping.
    internal sealed class NativeObservationFrames
    {
        internal const int Limit = 4 << 20;
        const int Minimum = 128 << 10;
        const int MaxCopies = 8192;

        sealed class Frame
        {
            internal long PublicId, WorkerId;
            internal string Scope;
            internal object[] Rows;
            internal string[] Fragments;
            internal byte[] Data;
            internal int Size;
            internal ArraySegment<byte>[] Spans;
            internal readonly Dictionary<string, ArraySegment<byte>> Ranges =
                new Dictionary<string, ArraySegment<byte>>();
        }

        Frame last;
        byte[] spare;

        internal static string Scope(Dictionary<string, object> graph)
        {
            return Wire.Json(new[] { graph["session"], graph["roots"] });
        }

        internal long? Prepare(string method, ref Dictionary<string, object> parameters)
        {
            if (method != "inspect" || !parameters.ContainsKey("query")) return null;
            var query = Wire.Object(parameters["query"]);
            if (!query.ContainsKey("observationBase") || Wire.Str(query, "kind") != "nodes") return null;
            long basis = (long)Wire.Num(query, "observationBase", 0, 9007199254740991L, true);
            long worker = last != null && basis > 0 && basis == last.PublicId ? last.WorkerId : 0;
            parameters = new Dictionary<string, object>(parameters);
            var forwarded = new Dictionary<string, object>(query);
            parameters["query"] = forwarded;
            forwarded["observationBase"] = worker;
            return worker;
        }

        // Reconstruct the graph before pointer observation. Parse every new
        // row through the usual worker envelope. Reuse immutable parsed rows
        // only on a validated reference, and never splice raw worker JSON.
        internal NativeObservationGraph.Publication Accept(
            Dictionary<string, object> graph, long workerId, long publicId, long basis)
        {
            string scope = Scope(graph);
            var prior = last != null && basis > 0 && basis == last.WorkerId && last.Scope == scope ? last : null;
            last = null;
            var rows = Wire.Array(graph["nodes"]);
            var fragments = new string[rows.Length];
            var next = new Frame { Rows = rows, Fragments = fragments, Scope = scope, WorkerId = workerId, PublicId = publicId };
            next.Spans = new ArraySegment<byte>[rows.Length];
            var used = new HashSet<int>();
            NativeObservationGraph.RowEncoder encoder = null;
            for (int i = 0; i < rows.Length; i++)
            {
                if (rows[i] is int)
                {
                    int index = (int)rows[i];
                    if (prior == null || index < 0 || index >= prior.Rows.Length || !used.Add(index))
                        throw new Failure("observation_unavailable", "invalid worker observation reference");
                    rows[i] = prior.Rows[index];
                    fragments[i] = prior.Fragments[index];
                    next.Spans[i] = prior.Spans[index];
                }
                else
                {
                    if (encoder == null) encoder = new NativeObservationGraph.RowEncoder();
                    fragments[i] = encoder.Encode(Wire.Object(rows[i]));
                }
            }
            graph["nodes"] = rows;
            return new NativeObservationGraph.Publication(graph, fragments,
                (prefix, suffix) => Publish(prefix, suffix, next, prior, (string)graph["session"]));
        }

        string Publish(string prefix, string suffix, Frame next, Frame prior, string session)
        {
            // Validated references already name exact UTF-8 bytes. Assemble
            // a delta without materializing a second full UTF-16 JSON line.
            var utf8 = Encoding.UTF8;
            int offset = utf8.GetByteCount(prefix);
            int size = offset + utf8.GetByteCount(suffix) + Math.Max(0, next.Rows.Length - 1);
            for (int i = 0; i < next.Rows.Length; i++)
                size += next.Spans[i].Array != null ? next.Spans[i].Count : utf8.GetByteCount(next.Fragments[i]);
            if (size < Minimum || size > Limit) return null;
            // A changing title or text token should not allocate a new large
            // array every frame. Only Size bytes belong to the response.
            next.Size = size;
            next.Data = spare != null && spare.Length >= size ? spare : new byte[(size + 65535) & ~65535];
            spare = null;
            utf8.GetBytes(prefix, 0, prefix.Length, next.Data, 0);
            var patch = new Patch();
            for (int i = 0; i < next.Rows.Length; i++)
            {
                if (i != 0) next.Data[offset++] = (byte)',';
                var id = Wire.Str(Wire.Object(next.Rows[i]), "id");
                var retained = next.Spans[i];
                int length;
                if (retained.Array != null)
                {
                    length = retained.Count;
                    Buffer.BlockCopy(retained.Array, retained.Offset, next.Data, offset, length);
                    patch.Copy(offset, retained.Offset, length);
                }
                else
                {
                    string fragment = next.Fragments[i];
                    length = utf8.GetBytes(fragment, 0, fragment.Length, next.Data, offset);
                    ArraySegment<byte> source;
                    if (prior != null && prior.Ranges.TryGetValue(id, out source))
                        patch.Match(new ArraySegment<byte>(next.Data, offset, length), source);
                }
                next.Spans[i] = new ArraySegment<byte>(next.Data, offset, length);
                next.Ranges.Add(id, next.Spans[i]);
                offset += length;
            }
            utf8.GetBytes(suffix, 0, suffix.Length, next.Data, offset);
            // Recycle only the discarded storage. The previous observation
            // has no live content after matching all spans.
            if (prior != null)
            {
                spare = prior.Data;
                Array.Clear(spare, 0, spare.Length);
            }
            last = next;
            return prior == null ? null : patch.Encode(prior.PublicId, next, session);
        }

        // Text ranges get fresh tokens even if the rest of the control is
        // unchanged. Compare both ends of that same control's actual UTF-8
        // bytes. Pool entries, new ranges and the current stamp stay literal.
        sealed class Patch
        {
            readonly List<int[]> copies = new List<int[]>();
            int cursor, saved;

            internal void Copy(int current, int source, int length)
            {
                if (length < 64 || copies.Count >= MaxCopies) return;
                copies.Add(new[] { current - cursor, source, length });
                cursor = current + length;
                saved += length;
            }

            internal void Match(ArraySegment<byte> current, ArraySegment<byte> source)
            {
                int common = Math.Min(current.Count, source.Count);
                int start = 0, end = 0;
                while (start < common && current.Array[current.Offset + start] == source.Array[source.Offset + start])
                    start++;
                Copy(current.Offset, source.Offset, start);
                int a = current.Offset + current.Count, b = source.Offset + source.Count;
                while (end < common - start && current.Array[a - end - 1] == source.Array[b - end - 1])
                    end++;
                Copy(a - end, b - end, end);
            }

            internal string Encode(long basis, Frame next, string session)
            {
                int size = next.Size;
                if (saved < size / 2) return null;
                using (var literal = new MemoryStream(size - saved))
                {
                    int position = 0;
                    foreach (var copy in copies)
                    {
                        literal.Write(next.Data, position, copy[0]);
                        position += copy[0] + copy[2];
                    }
                    literal.Write(next.Data, position, size - position);
                    var result = Wire.Obj("base", basis, "copies", copies, "kind", "windowsObservationDelta",
                                          "literal", Convert.ToBase64String(literal.GetBuffer(), 0, (int)literal.Length),
                                          "size", size);
                    string compact = Wire.Json(Wire.Obj("id", next.PublicId, "result", result, "session", session, "version", 6));
                    return Encoding.UTF8.GetByteCount(compact) < size ? compact : null;
                }
            }
        }
    }
}
