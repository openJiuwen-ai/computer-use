// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using UIA = NativeUIA;
using System.Collections.Generic;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal sealed class NativeUiaScroll : INativeScrollProvider
    {
        readonly NativeReadStore store;
        readonly NativeUiaBoundary boundary;
        internal NativeUiaScroll(NativeReadStore store)
        {
            this.store = store;
            boundary = new NativeUiaBoundary(store);
        }

        // ScrollItem exposes visibility preparation on a row. Its containing control owns page
        // scrolling; ScrollIntoView would express a different operation.
        object ContainingPattern(UiaElement element, NativeWindowRecord window, NativeScrollState state, Request r)
        {
            object item;
            if (!element.TryGetCurrentPattern(ScrollItemPattern.Pattern, out item)) return null;
            var parent = UiaClient.Wrap(UiaClient.Call(() =>
                UiaClient.Current.ControlViewWalker.GetParentElement(element.Native)));
            object pattern;
            if (parent == null || !store.Within(parent, window, r) ||
                !parent.TryGetCurrentPattern(ScrollPattern.Pattern, out pattern))
                return null;

            // A detached WPF item can still report its old parent and window. Require the live
            // viewport to publish the retained runtime identity before operating on its behalf.
            var id = element.GetRuntimeId();
            if (id.Length == 0)
                throw new Failure("input_unavailable", "the original scroll item could not be identified");
            var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                AutomationElement.RuntimeIdProperty.Id, id));
            r.Check();
            var currentItem = UiaClient.Call(() => parent.Native.FindFirst((UIA.TreeScope)4, condition));
            r.Check();
            if (currentItem == null ||
                UiaClient.Call(() => UiaClient.Current.CompareElements(currentItem, element.Native)) == 0)
                throw new Failure("stale_target", "the original item has left its scroll viewport");
            // A new nested viewport can still leave the old outer viewport in the item's ancestor chain.
            var currentParent = UiaClient.Call(() => UiaClient.Current.ControlViewWalker.GetParentElement(currentItem));
            if (currentParent == null || UiaClient.Call(() => UiaClient.Current.CompareElements(currentParent, parent.Native)) == 0)
                throw new Failure("stale_target", "the original item moved to a different scroll viewport");
            state.ContainingViewport = NativeReadStore.Runtime(parent);
            if (String.IsNullOrEmpty(state.ContainingViewport))
                throw new Failure("input_unavailable", "the containing scroll viewport has no stable identity");
            state.Native = parent;
            state.LocatorEnabled = state.Enabled;
            state.Enabled = NativeUiaBoundary.Property(parent, AutomationElement.IsEnabledProperty, r) as bool?;
            return pattern;
        }

        public NativeScrollState Read(Dictionary<string, object> target, string[] within, string direction,
                                      bool needsPosition, Request r)
        {
            var window = boundary.Validate(target, within, r);
            var element = store.Node((string)target["node"], (string)target["surface"], r).Element;
            var role = NativeUiaBoundary.Property(element, AutomationElement.ControlTypeProperty, r) as ControlType;
            var state = new NativeScrollState
            {
                Native = element,
                Role = role == null ? null : role.ProgrammaticName,
                Label = NativeUiaBoundary.Label(element, r),
                Enabled = NativeUiaBoundary.Property(element, AutomationElement.IsEnabledProperty, r) as bool?
            };
            r.Check();
            object raw;
            if (!element.TryGetCurrentPattern(ScrollPattern.Pattern, out raw))
                raw = ContainingPattern(element, window, state, r);
            if (raw == null) state.Scrollable = false;
            else
            {
                var current = (UIA.IUIAutomationScrollPattern)raw;
                state.HasPattern = true;
                bool horizontal = direction == "left" || direction == "right";
                NativeScrollPatternObservation.Read(
                    state, needsPosition,
                    () => (horizontal ? current.CurrentHorizontallyScrollable : current.CurrentVerticallyScrollable) != 0,
                    () => horizontal ? current.CurrentHorizontalScrollPercent : current.CurrentVerticalScrollPercent,
                    () => horizontal ? current.CurrentHorizontalViewSize : current.CurrentVerticalViewSize);
            }

            // Revalidate the original item and its input window after provider callbacks.
            NativeUiaBoundary.SameWindow(window, boundary.Validate(target, within, r), r);
            return state;
        }

        public Action Prepare(NativeScrollState state, string direction, double pages, Request r)
        {
            r.Check();
            object raw;
            if (!((UiaElement)state.Native).TryGetCurrentPattern(ScrollPattern.Pattern, out raw))
                throw new Failure("input_unavailable", "the addressed ScrollPattern is no longer available");
            r.Check();
            var pattern = (UIA.IUIAutomationScrollPattern)raw;
            bool horizontal = direction == "left" || direction == "right";
            if (pages == 1)
            {
                var amount = direction == "up" || direction == "left" ? ScrollAmount.LargeDecrement : ScrollAmount.LargeIncrement;
                return () => pattern.Scroll((UIA.ScrollAmount)(horizontal ? amount : ScrollAmount.NoAmount), (UIA.ScrollAmount)(horizontal ? ScrollAmount.NoAmount : amount));
            }

            double percent = NativeScroll.FractionalPosition(state, direction, pages);
            return () => pattern.SetScrollPercent(horizontal ? percent : ScrollPattern.NoScroll, horizontal ? ScrollPattern.NoScroll : percent);
        }
    }
}
