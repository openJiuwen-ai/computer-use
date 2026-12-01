// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Automation;
using System.Windows.Automation.Text;

namespace ComputerUse.Windows
{
    // Segmented editors validate each section while typing. A selection across
    // several sections is not an ordinary text field, even when UIA exposes a
    // full document range. Choose this recipe before the first mutation.
    internal sealed partial class NativeUiaKeyboard : INativeKeyboardReplacementProvider
    {
        sealed class SegmentedReplacement : NativeTextReplacement
        {
            readonly NativeUiaKeyboard owner;
            readonly NativeKeyboardState state;
            readonly string requested;
            readonly string[] parts, layout;
            static readonly Regex Numbers = new Regex("[0-9]+", RegexOptions.CultureInvariant);
            static readonly Regex Runs = new Regex("[0-9]+|[^0-9]+", RegexOptions.CultureInvariant);

            SegmentedReplacement(NativeUiaKeyboard owner, NativeKeyboardState state, string current, string requested)
            {
                this.owner = owner;
                this.state = state;
                this.requested = requested;
                layout = Layout(current);
                parts = Numbers.Matches(requested).Cast<Match>().Select(match => match.Value).ToArray();
            }

            static string[] Layout(string text)
            {
                return Runs.Matches(text).Cast<Match>().Select(run => Numbers.IsMatch(run.Value) ? null : run.Value).ToArray();
            }
            internal static bool HasMultipleFields(string text)
            {
                return text.Length <= 128 && Numbers.Matches(text).Count >= 2 && Runs.Matches(text).Count <= 15;
            }

            static UiaTextRange Field(UiaTextRange document, Match match)
            {
                var range = document.Clone();
                range.MoveEndpointByRange(TextPatternRangeEndpoint.End, document, TextPatternRangeEndpoint.Start);
                if (range.MoveEndpointByUnit(TextPatternRangeEndpoint.End, TextUnit.Character, match.Index + match.Length) != match.Index + match.Length ||
                    range.MoveEndpointByUnit(TextPatternRangeEndpoint.Start, TextUnit.Character, match.Index) != match.Index ||
                    range.GetText(128) != match.Value)
                    return null;
                return range;
            }

            internal static NativeTextReplacement Offer(NativeUiaKeyboard owner, NativeKeyboardState state,
                                                         UiaTextRange document, string requested, Request request)
            {
                string current = document.GetText(129);
                if (current.Length == 0 || current.Length > 128 || requested.Length > 128)
                    return null;
                var before = Runs.Matches(current).Cast<Match>().ToArray();
                var after = Runs.Matches(requested).Cast<Match>().ToArray();
                if (before.Length != after.Length || before.Length < 3 || before.Length > 15 ||
                    Numbers.Matches(current).Count < 2)
                    return null;
                for (int i = 0; i < before.Length; i++)
                {
                    bool number = Numbers.IsMatch(before[i].Value);
                    if (number != Numbers.IsMatch(after[i].Value) || !number && before[i].Value != after[i].Value)
                        return null;
                    var field = Field(document, before[i]);
                    request.Check();
                    if (field == null || (field.GetAttributeValue(TextPattern.IsReadOnlyAttribute) as bool?) != !number)
                        return null;
                    request.Check();
                }
                return new SegmentedReplacement(owner, state, current, requested);
            }

            string Current(Request r)
            {
                var text = owner.TextPatternFor(state, r).DocumentRange.GetText(129);
                r.Check();
                if (text.Length > 128 || !Layout(text).SequenceEqual(layout))
                    throw new Failure("input_unavailable", "the addressed segmented editor changed its format or became unreadable");
                return text;
            }

            internal override int Count
            {
                get
                {
                    return parts.Length;
                }
            }

            internal override NativeTextSegment Segment(int index, Request r)
            {
                string text = Current(r);
                var match = Numbers.Matches(text)[index];
                if (match.Value == parts[index])
                    return null;
                var pattern = owner.TextPatternFor(state, r);
                var document = pattern.DocumentRange;
                if (document.GetText(129) != text)
                    throw new Failure("input_unavailable", "segmented editor text changed while selecting its range");
                var range = Field(document, match);
                if (range == null || (range.GetAttributeValue(TextPattern.IsReadOnlyAttribute) as bool?) != false)
                    throw new Failure("input_unavailable", "the addressed segment is no longer a writable range");
                return new NativeTextSegment
                {
                    Text = parts[index],
                    Select = () =>
                    {
                        r.Check();
                        range.Select();
                        r.Check();
                    },
                    Progress = position =>
                    {
                        string current = owner.TextPatternFor(state, r).DocumentRange.GetText(129);
                        r.Check();
                        if (current.Length > 128 || !Layout(current).SequenceEqual(layout))
                            return false;
                        var numbers = Numbers.Matches(current);
                        return numbers.Count == parts.Length && numbers[index].Value.TrimStart('0') == parts[index].Substring(0, position).TrimStart('0');
                    },
                    Selected = () =>
                    {
                        r.Check();
                        var selected = owner.TextPatternFor(state, r).GetSelection();
                        r.Check();
                        return selected.Length == 1 && selected[0].CompareEndpoints(TextPatternRangeEndpoint.Start, range, TextPatternRangeEndpoint.Start) == 0 && selected[0].CompareEndpoints(TextPatternRangeEndpoint.End, range, TextPatternRangeEndpoint.End) == 0;
                    },
                    Applied = () => Numbers.Matches(Current(r))[index].Value == parts[index]
                };
            }

            internal override bool Applied(Request r)
            {
                return Current(r) == requested;
            }
        }

        public NativeTextReplacement Replacement(NativeKeyboardState state, string text, Request r)
        {
            if (!state.TextSelection || !SegmentedReplacement.HasMultipleFields(text))
                return null;
            try
            {
                return SegmentedReplacement.Offer(this, state, TextPatternFor(state, r).DocumentRange, text, r);
            }
            catch (COMException)
            {
                r.Check();
                return null;
            }
        }
    }
}
