// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// The portable runner exercises actual write contracts. GUI and Framework-only
// types referenced by unrelated routes have no OS implementation on this host.
namespace System.Web.Script.Serialization
{
    public sealed class JavaScriptSerializer
    {
        public int MaxJsonLength { get; set; }
        public int RecursionLimit { get; set; }
        [System.ThreadStatic] internal static int Serializations;
        public string Serialize(object value)
        {
            Serializations++;
            return System.Text.Json.JsonSerializer.Serialize(value);
        }
        public object DeserializeObject(string value) { return Convert(System.Text.Json.JsonDocument.Parse(value).RootElement); }
        static object Convert(System.Text.Json.JsonElement value)
        {
            switch (value.ValueKind)
            {
                case System.Text.Json.JsonValueKind.Object:
                    var result = new System.Collections.Generic.Dictionary<string, object>();
                    foreach (var property in value.EnumerateObject()) result[property.Name] = Convert(property.Value);
                    return result;
                case System.Text.Json.JsonValueKind.Array:
                    var array = new System.Collections.Generic.List<object>();
                    foreach (var item in value.EnumerateArray()) array.Add(Convert(item));
                    return array.ToArray();
                case System.Text.Json.JsonValueKind.String: return value.GetString();
                case System.Text.Json.JsonValueKind.Number:
                    int integer;
                    return value.TryGetInt32(out integer) ? (object)integer : value.GetDouble();
                case System.Text.Json.JsonValueKind.True: return true;
                case System.Text.Json.JsonValueKind.False: return false;
                default: return null;
            }
        }
    }
}

namespace System.Windows.Automation
{
    internal sealed class ElementNotAvailableException : System.Exception {}
    internal sealed class ControlType
    {
        internal static readonly ControlType Edit = new ControlType(), Document = new ControlType();
    }
}

namespace ComputerUse.Windows
{
    internal sealed class NativeWindowRecord {}
    internal sealed class NativeNodeRecord { internal bool Outside; }
    internal sealed class NativeFieldUnavailable : System.Exception {}
    internal static class NativeReadStore
    {
        internal static void Note(System.Collections.Generic.List<string> notes, string value) { notes.Add(value); }
    }

}

namespace System.Windows.Automation.Text
{
    internal enum TextPatternRangeEndpoint { Start, End }
    internal enum TextUnit { Character }
}
namespace System.Windows.Automation
{
    internal static class TextPattern { internal static readonly object IsReadOnlyAttribute = new object(); }
}
namespace ComputerUse.Windows
{
    using System;
    using System.Windows.Automation.Text;

    internal sealed class UiaTextRange
    {
        internal string Text;
        internal int Start, End;
        internal Func<int, int, bool?> ReadOnly;
        internal UiaTextRange Clone() { return (UiaTextRange)MemberwiseClone(); }
        internal string GetText(int limit) { return Text.Substring(Start, Math.Min(limit, End - Start)); }
        internal object GetAttributeValue(object _field) { return ReadOnly(Start, End); }
        internal void MoveEndpointByRange(TextPatternRangeEndpoint endpoint, UiaTextRange other, TextPatternRangeEndpoint which)
        {
            int target = which == TextPatternRangeEndpoint.Start ? other.Start : other.End;
            if (endpoint == TextPatternRangeEndpoint.Start) Start = target; else End = target;
        }
        internal int MoveEndpointByUnit(TextPatternRangeEndpoint endpoint, TextUnit _unit, int count)
        {
            if (endpoint == TextPatternRangeEndpoint.Start) Start += count; else End += count;
            return count;
        }
        internal int CompareEndpoints(TextPatternRangeEndpoint endpoint, UiaTextRange other, TextPatternRangeEndpoint which)
        {
            return (endpoint == TextPatternRangeEndpoint.Start ? Start : End) -
                   (which == TextPatternRangeEndpoint.Start ? other.Start : other.End);
        }
        internal void Select() { throw new Exception("Capability queries must not change selection"); }
    }
    internal sealed class UiaTextPattern
    {
        internal UiaTextRange DocumentRange;
        internal UiaTextRange[] GetSelection() { return new UiaTextRange[0]; }
    }
    internal sealed partial class NativeUiaKeyboard
    {
        internal UiaTextPattern Pattern;
        UiaTextPattern TextPatternFor(NativeKeyboardState _state, Request _request) { return Pattern; }
    }
}

namespace ComputerUse.Windows
{
    internal sealed class NativeApplicationLaunch
    {
        internal object Reopen(System.Collections.Generic.Dictionary<string, object> target, Request r)
        { throw new System.NotSupportedException(); }
        internal void Require(string id) { throw new System.NotSupportedException(); }
        internal object Execute(NativeWriteOperation op, System.Collections.Generic.Dictionary<string, object> target,
            System.Collections.Generic.Dictionary<string, object> command, Request r) { throw new System.NotSupportedException(); }
        internal object Inspect(NativeWriteOperation op, System.Collections.Generic.Dictionary<string, object> target, Request r)
        { throw new System.NotSupportedException(); }
        internal object Lookup(System.Collections.Generic.Dictionary<string, object> query, Request r)
        { throw new System.NotSupportedException(); }
    }
}
