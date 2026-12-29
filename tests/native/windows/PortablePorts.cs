// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// The portable runner exercises actual write contracts. GUI and Framework-only
// types referenced by unrelated routes have no OS implementation on this host.
namespace System.Web.Script.Serialization
{
    using System.Text.Json;

    public sealed class JavaScriptSerializer
    {
        public int MaxJsonLength { get; set; }
        public int RecursionLimit { get; set; }
        [System.ThreadStatic] internal static int Serializations;
        [System.ThreadStatic] internal static int SerializedNodes;
        public string Serialize(object value)
        {
            Serializations++;
            var node = value as System.Collections.Generic.Dictionary<string, object>;
            if (node != null && node.ContainsKey("id") && node.ContainsKey("properties")) SerializedNodes++;
            return System.Text.Json.JsonSerializer.Serialize(value);
        }
        public object DeserializeObject(string value)
        {
            using (var document = JsonDocument.Parse(value))
            {
                return Convert(document.RootElement);
            }
        }

        static object Convert(JsonElement value)
        {
            switch (value.ValueKind)
            {
                case JsonValueKind.Object:
                    var result = new System.Collections.Generic.Dictionary<string, object>();
                    foreach (var property in value.EnumerateObject()) result[property.Name] = Convert(property.Value);
                    return result;
                case JsonValueKind.Array:
                    var items = new object[value.GetArrayLength()];
                    int index = 0;
                    foreach (var item in value.EnumerateArray()) items[index++] = Convert(item);
                    return items;
                case JsonValueKind.String:
                    return value.GetString();
                case JsonValueKind.Number:
                    // Wire.Array consumers unbox span offsets as Int32.
                    int integer;
                    if (value.TryGetInt32(out integer)) return integer;
                    return value.GetDouble();
                case JsonValueKind.True:
                case JsonValueKind.False:
                    return value.GetBoolean();
                case JsonValueKind.Null:
                    return null;
                default:
                    throw new JsonException("Unexpected portable input value.");
            }
        }
    }
}

namespace ComputerUse.Windows
{
    // The portable intent runner injects its own capture backend. The real
    // frame stream requires a separate Windows capture worker.
    internal abstract class NativeCapture : INativeCaptureBackend
    {
        internal abstract void Attach(FrameStreamHost host);
        public abstract object Capture(System.Collections.Generic.Dictionary<string, object> target,
            string kind, int maxDimension, bool visualText, Request request);
    }

    internal sealed class FrameStreamHost
    {
        internal object Run(System.Collections.Generic.Dictionary<string, object> parameters)
        {
            throw new System.PlatformNotSupportedException("Frame streaming requires the Windows capture worker.");
        }

        internal void Stop() { }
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
