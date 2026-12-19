// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeWindowsPointer
    {
        sealed partial class ClientPoint : INativeWindowViewport
        {
            static bool Contains(UiaElement parent, UiaElement candidate, Request r)
            {
                for (int depth = 0; candidate != null && depth < 48; depth++)
                {
                    r.Check();
                    if (UiaClient.Call(() => UiaClient.Current.CompareElements(parent.Native, candidate.Native)) != 0)
                        return true;
                    candidate = UiaClient.Parent(candidate);
                }
                return false;
            }

            // Only an unambiguous nested branch may substitute for a wheel
            // at this pixel. Reproject it on every read, retaining its runtime ID.
            public NativeScrollState ReadViewport(string direction, bool needsPosition, Request r)
            {
                Refresh(r);
                var point = location;
                var host = UiaElement.FromHandle(receiver.Handle);
                if (host == null) throw new Failure("input_unavailable", "the mouse receiver has no UIA viewport");
                var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                    AutomationElement.IsScrollPatternAvailableProperty.Id, true));
                var matches = UiaClient.Call(() => host.Native.FindAll((UIA.TreeScope)5, condition));
                r.Check();
                UiaElement selected = null;
                UIA.IUIAutomationScrollPattern pattern = null;
                bool horizontal = direction == "left" || direction == "right";
                int count = matches == null ? 0 : matches.Length;
                for (int i = 0; i < count; i++)
                {
                    r.Check();
                    var element = UiaClient.Wrap(UiaClient.Call(() => matches.GetElement(i)));
                    if (element == null) continue;
                    var raw = NativeUiaBoundary.Property(element, AutomationElement.BoundingRectangleProperty, r);
                    if (!(raw is Rect)) continue;
                    var bounds = (Rect)raw;
                    if (bounds.IsEmpty || point.X < bounds.Left || point.X >= bounds.Right ||
                        point.Y < bounds.Top || point.Y >= bounds.Bottom ||
                        Equals(NativeUiaBoundary.Property(element, AutomationElement.IsOffscreenProperty, r), true))
                        continue;
                    object candidate;
                    if (!element.TryGetCurrentPattern(ScrollPattern.Pattern, out candidate)) continue;
                    var scroll = (UIA.IUIAutomationScrollPattern)candidate;
                    if ((horizontal ? scroll.CurrentHorizontallyScrollable : scroll.CurrentVerticallyScrollable) == 0)
                        continue;
                    if (selected != null)
                    {
                        if (Contains(element, selected, r)) continue;
                        if (!Contains(selected, element, r))
                            throw new Failure("input_unavailable", "overlapping independent scroll areas cover the pixel");
                    }
                    selected = element;
                    pattern = scroll;
                }
                if (selected == null)
                    throw new Failure("input_unavailable", "no directed scroll pattern covers the original point");
                var id = NativeReadStore.Runtime(selected);
                if (String.IsNullOrEmpty(id))
                    throw new Failure("input_unavailable", "the scroll area has no retained identity");
                var state = new NativeScrollState {
                    Native = selected, ContainingViewport = id, LocatorEnabled = true,
                    Role = "ControlType.Pane", Label = "Window scroll area",
                    Enabled = NativeUiaBoundary.Property(selected, AutomationElement.IsEnabledProperty, r) as bool?
                };
                NativeScrollPatternObservation.Read(state, needsPosition, () => true,
                    () => horizontal ? pattern.CurrentHorizontalScrollPercent : pattern.CurrentVerticalScrollPercent,
                    () => horizontal ? pattern.CurrentHorizontalViewSize : pattern.CurrentVerticalViewSize);
                Refresh(r);
                if (location.X != point.X || location.Y != point.Y)
                    throw new Failure("input_unavailable", "the original image point moved during viewport discovery");
                return state;
            }
        }
    }
}
