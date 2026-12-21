// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Windows.Automation.Text;

namespace ComputerUse.Windows
{
    // A supplemental, passive reading view. Native line units may represent
    // layout absent from GetText, or fall back to a larger provider unit. They
    // never rewrite the immutable body, establish caret state or grant input.
    internal sealed partial class NativeReadText
    {
        internal object LineRanges(Request request)
        {
            CheckIdentity();
            var anchor = PositionAnchor();
            // Windows Edit proxies can focus a control while moving even a cloned
            // range. This also occurs on native COM TextPattern for multiline edits.
            // Resolve the exact HWND peer, never a windowless child's host.
            var edit = EditLayoutWindow(request);
            if (edit != IntPtr.Zero) return EditLineRanges(edit, anchor, request);
            var records = new List<object>();
            var observedRanges = new List<UiaTextRange>();
            string state = "partial", detail = "At most 32 native line-unit spans; providers may substitute a larger unit.";
            bool reachedEnd = false, completePreview = true, coveredText = true;
            int coveredEnd = 0;
            int remaining = 16384;
            var line = Document.Clone();
            line.MoveEndpointByRange(TextPatternRangeEndpoint.End, line, TextPatternRangeEndpoint.Start);
            check();
            line.ExpandToEnclosingUnit(TextUnit.Line);
            check();
            UiaTextRange previous = null;
            for (int i = 0; i < 32; i++)
            {
                check();
                var record = Wire.Obj("values", Wire.Obj(), "fieldStatus", Wire.Obj());
                var errors = Wire.Object(record["fieldStatus"]);
                try
                {
                    if (line.CompareEndpoints(TextPatternRangeEndpoint.Start, Document, TextPatternRangeEndpoint.End) > 0 || line.CompareEndpoints(TextPatternRangeEndpoint.End, Document, TextPatternRangeEndpoint.Start) < 0)
                    {
                        detail = "Native line movement left the original document; no outside text was read.";
                        break;
                    }

                    // Clamp before any range text/prefix read. Move can cross
                    // the original document into adjacent controls in a host.
                    var part = line.Clone();
                    check();
                    observedRanges.Add(part);
                    if (part.CompareEndpoints(TextPatternRangeEndpoint.Start, Document, TextPatternRangeEndpoint.Start) < 0)
                        part.MoveEndpointByRange(TextPatternRangeEndpoint.Start, Document, TextPatternRangeEndpoint.Start);
                    if (part.CompareEndpoints(TextPatternRangeEndpoint.End, Document, TextPatternRangeEndpoint.End) > 0)
                        part.MoveEndpointByRange(TextPatternRangeEndpoint.End, Document, TextPatternRangeEndpoint.End);
                    check();
                    if (previous != null && (part.CompareEndpoints(TextPatternRangeEndpoint.Start, previous, TextPatternRangeEndpoint.End) < 0 || part.CompareEndpoints(TextPatternRangeEndpoint.End, previous, TextPatternRangeEndpoint.End) <= 0))
                        throw new NativeFieldUnavailable("error", "Native line units repeated or overlapped a previous span");
                    var position = Position(part, anchor);
                    // Distinct provider endpoints can map to the same plain-
                    // text offset (e.g. block markup). Native gaps are allowed;
                    // missing source characters stay explicitly unsegmented.
                    if ((int)position["start"] < coveredEnd)
                        throw new NativeFieldUnavailable("error", "Native line units overlap in the captured text");
                    if ((int)position["start"] != coveredEnd)
                        coveredText = false;
                    coveredEnd = (int)position["end"];
                    string text = anchor.Text.Substring((int)position["start"], (int)position["end"] - (int)position["start"]);
                    int length = Math.Min(text.Length, remaining);
                    if (length > 0 && Char.IsHighSurrogate(text[length - 1]))
                        length--;
                    position["text"] = text.Substring(0, length);
                    remaining -= length;
                    if (length != text.Length)
                    {
                        completePreview = false;
                        errors["text"] = Wire.Obj("state", "truncated", "detail", "Shared 16384 UTF-16 line preview budget exhausted; positions retain their native range.");
                    }

                    record["values"] = position;
                    reachedEnd = part.CompareEndpoints(TextPatternRangeEndpoint.End, Document, TextPatternRangeEndpoint.End) == 0;
                    check();
                    records.Add(record);
                    previous = part;
                    if (reachedEnd)
                    {
                        state = anchor.Complete && completePreview && coveredText ? "complete" : "partial";
                        if (!coveredText)
                            detail = "Some original text is outside the returned native line units; it remains in the unchanged document body.";
                        break;
                    }

                    if (remaining == 0)
                    {
                        detail = "Line preview budget exhausted before document end; the remaining layout is unread.";
                        break;
                    }

                    var before = line.Clone();
                    int moved = line.Move(TextUnit.Line, 1);
                    check();
                    if (moved <= 0 || line.CompareEndpoints(TextPatternRangeEndpoint.Start, before, TextPatternRangeEndpoint.Start) <= 0)
                    {
                        detail = "Native line movement stopped before document end; the remaining layout is unconfirmed.";
                        break;
                    }
                }
                catch (Exception error)
                {
                    errors["position"] = NativeReadBackend.Status(error);
                    if (!records.Contains(record))
                        records.Add(record);
                    detail = "A native line-unit span could not be confirmed; the remaining layout is unread.";
                    break;
                }
            }

            var result = Wire.Obj("source", Source + ".TextUnit.Line", "requestedUnit", "Line", "unitSupport", "unconfirmed", "anchor", AnchorFacts(anchor), "ranges", records, "state", state, "documentEndReached", reachedEnd, "detail", detail);
            ObservedRanges["Text.LineRanges"] = observedRanges.ToArray();
            try
            {
                VerifyAnchor(anchor);
            }
            catch (Exception error)
            {
                result["state"] = "partial";
                result["documentEndReached"] = false;
                result["anchorStatus"] = NativeReadBackend.Status(error);
                foreach (Dictionary<string, object> record in records)
                {
                    record["values"] = Wire.Obj();
                    Wire.Object(record["fieldStatus"])["position"] = result["anchorStatus"];
                }
            }

            CheckIdentity();
            return result;
        }

        IntPtr EditLayoutWindow(Request request)
        {
            if (pattern == null) return IntPtr.Zero;
            var handle = legacyEdit;
            if (handle == IntPtr.Zero)
            {
                int raw = element.Current.NativeWindowHandle;
                if (raw == 0) return IntPtr.Zero;
                handle = new IntPtr(raw);
            }
            var evidence = NativeCharacterWin32.ClassEvidence(handle, request);
            if (!evidence.Edit && !evidence.RichEdit20) return IntPtr.Zero;
            if (legacyEdit == IntPtr.Zero)
            {
                var peer = UiaElement.FromHandle(handle);
                if (peer == null || NativeReadStore.Runtime(peer) != NativeReadStore.Runtime(element))
                    return IntPtr.Zero;
            }
            return handle;
        }

        object EditLineRanges(IntPtr edit, Anchor anchor, Request request)
        {
            // Keep the provider's document and verify offsets before reporting layout.
            Func<uint, int, int> query = (message, index) => {
                CheckIdentity();
                UIntPtr reply;
                uint timeout = (uint)Math.Max(1, Math.Min(80, request.Deadline - Wire.Now));
                if (Native.SendMessageTimeoutRaw(edit, message, new IntPtr(index), IntPtr.Zero,
                                                 2 | 32, timeout, out reply) == IntPtr.Zero)
                    throw new NativeFieldUnavailable("error", "The edit did not answer its line-layout query");
                return unchecked((int)reply.ToUInt64());
            };
            int lines = query(0x00ba, 0); // EM_GETLINECOUNT includes soft wraps.
            int units = query(0x000e, 0); // WM_GETTEXTLENGTH
            if (lines < 1 || units < anchor.Text.Length || anchor.Complete && units != anchor.Text.Length)
                throw new NativeFieldUnavailable("error", "The native edit and its text snapshot disagree");
            var records = new List<object>();
            int start = 0, remaining = 16384;
            bool reachedEnd = false;
            for (int i = 0; i < lines && i < 32 && remaining > 0; i++)
            {
                int end = i + 1 == lines ? units : query(0x00bb, i + 1); // EM_LINEINDEX
                if (end < start || end > units)
                    throw new NativeFieldUnavailable("error", "The native edit layout changed during the read");
                if (end > anchor.Text.Length)
                    break;
                int span = end - start;
                int length = Math.Min(span, remaining);
                if (length > 0 && Char.IsHighSurrogate(anchor.Text[start + length - 1])) length--;
                var status = Wire.Obj();
                if (length < span)
                    status["text"] = Wire.Obj("state", "truncated", "detail", "The line preview budget was exhausted.");
                records.Add(Wire.Obj("values", Wire.Obj("start", start, "end", end, "degenerate", start == end,
                    "text", anchor.Text.Substring(start, length)), "fieldStatus", status));
                remaining -= length;
                start = end;
                reachedEnd = i + 1 == lines;
                if (length < span) break;
            }
            VerifyAnchor(anchor);
            CheckIdentity();
            bool complete = reachedEnd && anchor.Complete && remaining == 16384 - units;
            return Wire.Obj("source", "Win32.Edit.EM_LINEINDEX", "requestedUnit", "Line", "unitSupport", "unconfirmed",
                            "anchor", AnchorFacts(anchor), "ranges", records, "state", complete ? "complete" : "partial",
                            "documentEndReached", reachedEnd, "detail", "Display lines from the original native edit.");
        }
    }
}
