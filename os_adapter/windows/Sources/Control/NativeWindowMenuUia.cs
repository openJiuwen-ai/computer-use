// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeUiaObjects : INativeMenuOwner
    {
        readonly Func<Dictionary<string, object>, Request, object> pair;
        DirectedInputClient menuOwner;

        public void ReturnMenu(Request r)
        {
            var previous = menuOwner;
            if (previous == null) return;
            menuOwner = null;
            try
            {
                if (!previous.ReturnMenu(r)) return;
                r.Effect = true;
                var entry = r.ClickPreparation.Preparing("returnMenu");
                entry.Dispatch = "dispatched";
                entry.Observation = "confirmed";
            }
            catch
            {
                r.Effect = true;
                r.ClickPreparation.Preparing("returnMenu").Cleanup = "unknown";
                throw;
            }
        }

        bool OfferMenu(NativeObjectState state, NativeNodeRecord node, Request r)
        {
            if (pair == null) return false;
            var window = node.Window.Native;
            var parent = UiaClient.Parent(node.Element);
            if (parent == null) return false;
            bool top = parent.Native.CurrentControlType == ControlType.MenuBar.Id;
            IntPtr site = top ? window.Handle : parent.Native.CurrentNativeWindowHandle;
            if (top)
            {
                if (!DirectedActivation.CanPrepare(window, menu: true)) return false;
            }
            else if (parent.Native.CurrentControlType != ControlType.Menu.Id ||
                     site == IntPtr.Zero || Native.Class(site) != "#32768") return false;
            r.Check();
            var b = node.Element.Native.CurrentBoundingRectangle;
            var item = NativeMenuItem.Find(site, top, new Native.RECT {
                Left = b.left, Top = b.top, Right = b.right, Bottom = b.bottom
            });
            if (item == null || item.Popup != IntPtr.Zero || !top && !CanContinueMenu(window, item, r)) return false;
            state.Actions = new[] { item.Opens ? NativeClickAction.ShowMenu : NativeClickAction.SelectMenu };
            state.DispatchMenu = (op, request, result) => DispatchMenu(window, node.Surface, item, op, request, result);
            return true;
        }

        bool CanContinueMenu(Window window, NativeMenuItem item, Request r)
        {
            // The application may have opened this menu in response to a
            // shortcut. A previous reservation is only one source of proof.
            return menuOwner != null && menuOwner.MenuContains(item, r) ||
                   DirectedMenu.ExistingOwner(window, item.Site, item.Menu) != null;
        }

        internal NativeCapturedAction CapturedMenu(Window root, string surface, NativeMenuItem item, Request r)
        {
            if (pair == null || item == null || item.Popup != IntPtr.Zero) return null;
            if (item.Top ? !DirectedActivation.CanPrepare(root, menu: true) :
                !CanContinueMenu(root, item, r)) return null;
            return new NativeCapturedAction(item.Opens ? NativeClickAction.ShowMenu : NativeClickAction.SelectMenu,
                (op, request, result) => DispatchMenu(root, surface, item, op, request, result));
        }

        void DispatchMenu(Window root, string surface, NativeMenuItem item, NativeWriteOperation op, Request r,
                          Dictionary<string, object> result)
        {
            bool keep = false, entered = false, submitted = false, completed = false;
            try
            {
                op.CheckOwnership();
                if (item.Top || menuOwner == null || !menuOwner.MenuContains(item, r))
                {
                    menuOwner = new DirectedInputClient(pair, surface, root, root);
                    NativePreparationEffect focus = null;
                    menuOwner.BeginMenu(item, r, () => {
                        // The preparation reply is already in flight or
                        // received. Preserve it even on immediate takeover.
                        r.Effect = entered = true;
                        result["preparation"] = new[] { "localMenuFocus" };
                        if (op.ClickV1) focus = op.Click.Preparing("localMenuFocus");
                    });
                    if (focus != null)
                    {
                        focus.Dispatch = "dispatched";
                        focus.Observation = "confirmed";
                    }
                }
                if (menuOwner == null)
                    throw new Failure("input_unavailable", "the original menu owner is unavailable");
                r.Check();
                op.CheckOwnership();
                if (op.ClickV1) op.Click.BeginCall(r, "Win32.Menu", 0);
                else { r.Sending(); op.Dispatched = true; }
                submitted = true;
                result["dispatch"] = "unknown";
                keep = menuOwner.SelectMenu(item, r);
                if (op.ClickV1) op.Click.Completed();
                result["dispatch"] = "dispatched";
                completed = true;
                result["detail"] = "Sent the selection to the original native menu loop.";
                Native.NoteVisualInput();
                r.Check();
            }
            finally
            {
                var effects = new List<object>();
                if (entered) effects.Add(MenuEffect("preparation", "focus", "WM_ACTIVATE", submitted));
                if (entered && menuOwner != null && menuOwner.Repositioned)
                    effects.Add(MenuEffect("preparation", "application", "SetWindowPos", true));
                if (entered && menuOwner != null && menuOwner.MenuFocus != null)
                    effects.Add(MenuEffect("preparation", "focus", "WM_SETFOCUS", menuOwner.MenuFocus == "invoked"));
                if (submitted) effects.Add(MenuEffect("input", "keyboard", "Win32.Menu", completed));
                if ((!keep || !completed) && menuOwner != null)
                {
                    try { menuOwner.Cancel(r); }
                    catch (Exception error) { op.RetireWorker("menu handoff: " + error.Message); }
                    menuOwner = null;
                    if (submitted) effects.Add(MenuEffect("cleanup", "keyboard", "local menu release",
                                                          op.Cleanup == "complete"));
                }
                result["impact"] = Wire.Obj("coverage", "complete", "effects", effects,
                                            "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
            }
        }

        static object MenuEffect(string stage, string device, string mechanism, bool returned)
        {
            return Wire.Obj("stage", stage, "device", device, "transport", "process",
                            "mechanism", mechanism, "state", returned ? "invoked" : "possible");
        }
    }
}
