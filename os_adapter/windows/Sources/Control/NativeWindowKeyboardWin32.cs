// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeUiaKeyboard : INativeWindowKeyboardProvider, INativeAddressedKeyboardProvider
    {
        [StructLayout(LayoutKind.Sequential)]
        struct ComboInfo
        {
            internal int Size;
            internal Native.RECT Item, Button;
            internal int State;
            internal IntPtr Combo, Editor, List;
        }
        [DllImport("user32.dll")] static extern bool GetComboBoxInfo(IntPtr window, ref ComboInfo info);

        static void NotifySource(IntPtr handle, Request request, KeyboardPreparation trace)
        {
            UIntPtr ignored;
            trace.Enter("WM_SETFOCUS");
            if (Native.SendMessageTimeoutRaw(handle, 7, IntPtr.Zero, IntPtr.Zero, 1 | 2 | 32,
                (uint)Math.Max(1, Math.Min(250, request.Deadline - Wire.Now)), out ignored) == IntPtr.Zero)
                throw new Failure("execution_unknown", "the original window did not acknowledge local focus preparation");
            trace.Acknowledge();
            request.Check();
        }

        static bool ColdEditorHost(IntPtr root)
        {
            return !Native.IsIconic(root) && NativeWindowKeyboardFocus.Resolve(root) == IntPtr.Zero &&
                   DirectedActivation.NeedsFocus(root, requireNoCaret: true);
        }

        KeyboardOffer RestoreEditorOffer(NativeWindowRecord window, Dictionary<string, object> target, string[] within,
                                         string kind, string key, KeyboardSession session, Request r)
        {
            var root = window.Native;
            if (target["node"] != null || session.Prepared != null || !ColdEditorHost(root.Handle)) return null;
            var original = NativeEditorQuery.InactiveViews(root, key, r);
            if (original.Count == 0) return null;
            return new KeyboardOffer { Restore = (request, trace) => {
                NativeUiaBoundary.SameWindow(window, boundary.Validate(target, within, request), request);
                NativeInputAccess.RequireWindow(root.Handle);
                var eligible = NativeEditorQuery.InactiveViews(root, key, request, original);
                root.Validate();
                if (eligible.Count == 0 || !ColdEditorHost(root.Handle))
                    throw new Failure("input_unavailable", "the editor host changed before local focus preparation");
                NotifySource(root.Handle, request, trace);
                // Only the frame can choose among its child views. Some hosts
                // acknowledge WM_SETFOCUS but wait for WM_ACTIVATE to do so.
                if (ColdEditorHost(root.Handle) && NativeEditorQuery.InactiveViews(root, key, request, eligible).Count != 0)
                    DirectedActivation.RestoreEditor(root, request, trace);
                NativeEditorQuery.InactiveView editor;
                if (!eligible.TryGetValue(Native.Focus(root.Handle), out editor))
                    throw new Failure("input_unavailable", "the host did not restore an eligible editor");
                var view = editor.View;
                view.Validate();
                ScintillaInput.RequireRestored(editor.Document, message =>
                    NativeEditorQuery.Scalar(view.Handle, message, request, 100), session);
                var receiver = (DirectedReceiver)ResolveKeyboard(target, within, kind, session, request);
                receiver.RequireRestoredView(view);
                return receiver;
            } };
        }

        static IntPtr ComboEditor(IntPtr handle)
        {
            if (handle == IntPtr.Zero) return IntPtr.Zero;
            var info = new ComboInfo { Size = Marshal.SizeOf(typeof(ComboInfo)) };
            // CBS_DROPDOWNLIST has no editable item. Never use a selected row
            // or a separate popup list as the owner's text destination.
            if (!GetComboBoxInfo(handle, ref info) || info.Combo != handle || info.Editor == IntPtr.Zero ||
                info.Editor == handle || !Native.Inside(handle, info.Editor) ||
                (Native.GetWindowLongPtr(handle, -16).ToInt64() & 3) == 3) return IntPtr.Zero;
            return info.Editor;
        }

        internal static bool OwnWindow(NativeNodeRecord node, IntPtr handle, Request r)
        {
            if (handle == IntPtr.Zero) return false;
            try
            {
                var exact = UiaElement.FromHandle(handle);
                if (exact == null) return false;
                if (!String.IsNullOrEmpty(node.Runtime) && NativeReadStore.Runtime(exact) == node.Runtime) return true;
                return UiaClient.Call(() => UiaClient.Current.CompareElements(node.Element.Native, exact.Native)) != 0;
            }
            catch (Exception error)
            {
                NativeObservationOwnership.PropagateBoundary(error, r);
                return false;
            }
        }

        // A USER menu loop consumes keys while the editor underneath can
        // retain both focus and caret. It does not need editor preparation.
        static bool? OwnsMenu(IntPtr handle)
        {
            uint pid;
            uint thread = Native.GetWindowThreadProcessId(handle, out pid);
            var gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            if (thread == 0 || !Native.GetGUIThreadInfo(thread, ref gui)) return null;
            return gui.MenuOwner == handle;
        }

        DirectedReceiver MenuQueue(Dictionary<string, object> binding, string[] within, Window root)
        {
            return new DirectedReceiver(this, binding, within, root, root.Handle, null,
                NativeCharacterWin32.ClassIdentity(root.Handle), false, false, IntPtr.Zero, null, null, null,
                windowOnly: true, menuQueue: true);
        }

        public INativeWindowKeyboardReceiver Address(Dictionary<string, object> binding, string[] within,
                                                      string kind, bool pasteChord, Request r)
        {
            var identity = boundary.Address(binding, within, r);
            var root = identity.Window.Native;
            var node = identity.Node;
            if (kind == "key" && node == null && OwnsMenu(root.Handle) == true)
                return MenuQueue(binding, within, root);
            var receiver = NativeWindowKeyboardFocus.Sample(root.Handle);
            NativeWindowLocalEditor local = null;
            NativeWindowDocument document = null;
            bool shared = false;
            if (node == null)
            {
                // Current local recipient if known. If the queue query failed,
                // the application's own window is still an address.
                if (receiver == IntPtr.Zero) receiver = root.Handle;
            }
            else if (node.Element.Accessible != null && node.Element.Accessible.IsCell)
            {
                if (!node.Element.Accessible.OwnsEditor(node.Element, receiver))
                {
                    if (node.Element.Accessible.OtherCellEditor(node.Element, receiver))
                        throw new InputAddressUnavailable("sharedReceiver", "the active grid editor belongs to another cell");
                    throw new Failure("input_unavailable", "the addressed cell does not own this editor");
                }
            }
            else
            {
                var host = store.NativeHandle(node.Element, r);
                if (OwnWindow(node, host, r)) receiver = host;
                else
                {
                    // A selected item can be addressed through its own host
                    // before the covered view has restored keyboard focus.
                    shared = true;
                    if (receiver == IntPtr.Zero) receiver = host;
                    if (host == IntPtr.Zero)
                        throw new Failure("input_unavailable", "the shared receiver cannot address the original element");
                    if (kind == "key" && SelectionState(node, r) == true)
                        return SelectionReceiver(binding, within, root, node, host);
                    if (!NativeKeyboardRoute.Contains(root.Handle, host, receiver, true) || !ReportsFocus(node, r))
                    {
                        // Only the retained editor can supply this missing
                        // relationship. Do not enumerate or pick its siblings.
                        if (pair != null && DirectedActivation.CanPrepare(root))
                            document = NativeWindowDocument.ForEditor(store, root, node.Element, node.Runtime, host, r);
                        if (document != null) receiver = root.Handle;
                        else
                        {
                            local = NativeWindowLocalEditor.Find(store, host, node, r);
                            if (local == null || !NativeKeyboardRoute.Contains(root.Handle, host, receiver, true))
                                throw new InputAddressUnavailable("sharedReceiver",
                                    "no matching current editor, embedded document or local focus on the retained shared host");
                        }
                    }
                }
            }
            if (receiver == IntPtr.Zero || !Native.Inside(root.Handle, receiver))
                throw new Failure("input_unavailable", "the original local recipient is no longer in this window");
            return new DirectedReceiver(this, binding, within, root, receiver, node,
                NativeCharacterWin32.ClassIdentity(receiver), kind != "key", shared, IntPtr.Zero,
                local, null, document, node == null && receiver == root.Handle, addressed: true,
                pasteChord: pasteChord && document == null);
        }

        // A UIA provider can time out while the window's own MSAA client
        // still positively identifies the retained editor. Use the property
        // as one source during discovery only. CheckRecipient validates the
        // selected source again before the requested input.
        static bool ReportsFocus(NativeNodeRecord node, Request r)
        {
            return Equals(NativeObjectValueObservation.Property(
                () => NativeUiaBoundary.Property(node.Element, AutomationElement.HasKeyboardFocusProperty, r), r), true);
        }

        public INativeWindowKeyboardReceiver ResolveKeyboard(Dictionary<string, object> binding, string[] within,
                                                              string kind, KeyboardSession session, Request r)
        {
            var window = boundary.Validate(binding, within, r);
            var root = window.Native;
            var node = binding["node"] == null ? null : store.Node((string)binding["node"], (string)binding["surface"], r);
            if (kind == "key" && node == null && OwnsMenu(root.Handle) == true)
                return MenuQueue(binding, within, root);
            IntPtr receiver;
            bool shared = false;
            NativeWindowLocalEditor local = null;
            NativeWindowDocument document = null;
            bool allowDocument = pair != null && (kind == "focus" || kind == "paste" || session != null &&
                (kind == "insert" || kind == "key" || kind == "replace" && node != null));
            if (node == null)
            {
                receiver = NativeWindowKeyboardFocus.Resolve(root.Handle);
                if (receiver == IntPtr.Zero || receiver == root.Handle)
                {
                    local = NativeWindowLocalEditor.Find(store, root.Handle, null, r);
                    if (local != null) receiver = root.Handle;
                    else if (allowDocument && DirectedActivation.CanPrepare(root))
                    {
                        document = NativeWindowDocument.Find(store, root, r);
                        if (document != null) receiver = root.Handle;
                    }
                }
            }
            else if (node.Element.Accessible != null && node.Element.Accessible.IsCell)
            {
                receiver = NativeWindowKeyboardFocus.Resolve(root.Handle);
                if (!node.Element.Accessible.OwnsEditor(node.Element, receiver))
                    throw new Failure("input_unavailable", "the original cell does not own the active text editor");
            }
            else
            {
                var raw = NativeUiaBoundary.Property(node.Element, AutomationElement.NativeWindowHandleProperty, r);
                receiver = raw is int ? new IntPtr((int)raw) : IntPtr.Zero;
                shared = !OwnWindow(node, receiver, r);
                if (shared)
                {
                    receiver = NativeWindowKeyboardFocus.Resolve(root.Handle);
                    var host = store.NativeHandle(node.Element, r);
                    if (kind == "key" && host != IntPtr.Zero && SelectionState(node, r) == true)
                        return SelectionReceiver(binding, within, root, node, host);
                    if (allowDocument && DirectedActivation.CanPrepare(root))
                        document = NativeWindowDocument.ForEditor(store, root, node.Element, node.Runtime, host, r);
                    if (document != null) receiver = root.Handle;
                    else if (!ReportsFocus(node, r))
                    {
                        local = NativeWindowLocalEditor.Find(store, host, node, r);
                        if (local == null)
                            throw new Failure("input_unavailable", "the selected element is not the shared host's active editor");
                    }
                    if (receiver == IntPtr.Zero) receiver = host;
                    if (receiver == IntPtr.Zero || document == null && !NativeKeyboardRoute.Contains(root.Handle, host, receiver, true))
                        throw new Failure("input_unavailable", "the shared keyboard HWND cannot be bound to the selected element");
                }
            }
            // Even without a reported child, an App can handle messages on
            // its own HWND. Prefer a restorable editor before this fallback.
            bool windowOnly = receiver == IntPtr.Zero && node == null && (session != null || kind == "paste");
            if (windowOnly) receiver = root.Handle;
            if (receiver == IntPtr.Zero || !Native.Inside(root.Handle, receiver))
                throw new Failure("input_unavailable", "the window has no known local keyboard receiver; address the intended Element or explicitly use Computer for global input");
            IntPtr combo = IntPtr.Zero;
            if (!shared && node != null && Equals(NativeObjectValueObservation.Property(
                () => NativeUiaBoundary.Property(node.Element, AutomationElement.ControlTypeProperty, r), r),
                ControlType.ComboBox))
            {
                var editor = ComboEditor(receiver);
                if (editor != IntPtr.Zero)
                {
                    combo = receiver;
                    receiver = editor;
                }
            }
            var classes = NativeCharacterWin32.ClassEvidence(receiver, r);
            if (kind == "replace" && document == null && session == null && (shared || !(classes.Edit || classes.RichEdit20)))
                throw new Failure("input_unavailable", "the receiver needs a directed selection shortcut");
            var result = new DirectedReceiver(this, binding, within, root, receiver, node, classes, kind != "key" && kind != "focus",
                                               shared, combo, local, session, document, windowOnly);
            // After Tab the native HWND can remain identical even when the WPF
            // editor changes. Pin the receiver the framework actually reports.
            if (!windowOnly && session != null && node == null && receiver == root.Handle && local == null &&
                Native.WpfSource(receiver) && Native.GetForegroundWindow() != receiver)
            {
                var focused = LocalTextBox(window, true, r);
                if (focused != null) result.PinEditor(focused, r);
            }
            return result;
        }

        sealed class DirectedReceiver : INativeWindowKeyboardReceiver, INativeWindowKeyboardPair, INativeWindowSelectionInsert,
                                        INativeWindowPasteReceiver, INativeWindowShortcut, INativeWindowTextContinuation,
                                        INativeClipboardWindow, INativeWindowActivation, INativeWindowRangeReplacement,
                                        INativeWindowKeyboardPreparation, INativeWindowUnicodeText, INativeWindowPasteMenu
        {
            readonly NativeUiaKeyboard owner;
            DirectedInputClient pair;
            Request currentRequest;
            readonly Dictionary<string, object> binding;
            readonly string[] within;
            readonly Window root, recipient;
            readonly IntPtr combo;
            readonly NativeNodeRecord node;
            readonly NativeWindowLocalEditor local;
            readonly NativeWindowDocument document;
            readonly NativeCharacterClassEvidence classes;
            readonly bool writing, shared, directEditor, addressed, pasteChord, menuQueue, selectionItem;
            readonly KeyboardSession session;
            bool restoredView;
            UiaElement pinnedEditor;
            internal UiaElement PinnedEditor { get { return pinnedEditor; } }
            string pinnedRuntime;
            bool Cell { get { return node != null && node.Element.Accessible != null && node.Element.Accessible.IsCell; } }
            bool LocalFocusRequired { get { return node == null || shared && !selectionItem || Cell; } }
            public bool WindowOnly { get; private set; }
            bool Edit { get { return !shared && (classes.Edit || classes.RichEdit20); } }
            public bool EditPaste { get { return classes.PreferPasteMessage(shared); } }
            public NativePasteCommand FindPasteCommand(Request r)
            {
                if (node != null || root.Handle != recipient.Handle || document != null || pasteChord) return null;
                r.Check();
                root.Validate();
                return NativeMenuItem.SystemPaste(root.Handle, r);
            }
            [DllImport("user32.dll", EntryPoint = "PostMessageW", SetLastError = true)]
            static extern bool PostMessage(IntPtr hwnd, uint msg, IntPtr wParam, IntPtr lParam);
            [DllImport("user32.dll")] static extern IntPtr GetKeyboardLayout(uint thread);
            [DllImport("user32.dll", EntryPoint = "MapVirtualKeyExW")] static extern uint MapVirtualKeyEx(uint key, uint map, IntPtr layout);
            [DllImport("user32.dll", CharSet = CharSet.Unicode)]
            static extern int ToUnicodeEx(uint key, uint scan, byte[] state, StringBuilder chars, int length, uint flags, IntPtr layout);
            [DllImport("user32.dll")] static extern short GetKeyState(int key);

            internal DirectedReceiver(NativeUiaKeyboard owner, Dictionary<string, object> binding, string[] within,
                                    Window root, IntPtr receiver, NativeNodeRecord node,
                                    NativeCharacterClassEvidence classes, bool writing, bool shared, IntPtr combo,
                                    NativeWindowLocalEditor local, KeyboardSession session, NativeWindowDocument document,
                                    bool windowOnly, bool addressed = false, bool pasteChord = false, bool menuQueue = false,
                                    bool selectionItem = false)
            {
                WindowOnly = windowOnly;
                this.menuQueue = menuQueue;
                this.addressed = addressed;
                this.pasteChord = pasteChord;
                this.document = document;
                this.session = session;
                directEditor = session != null && !shared && classes.DocumentCommands;
                this.selectionItem = selectionItem;
                this.local = local;
                this.combo = combo;
                this.owner = owner; this.binding = binding; this.within = within; this.root = root;
                this.node = node; this.classes = classes; this.writing = writing; this.shared = shared;
                recipient = root.BindReceiver(receiver);
            }

            internal void RequireRestoredView(Window view)
            {
                if (!directEditor || recipient.Handle != view.Handle || recipient.Generation != view.Generation)
                    throw new Failure("input_unavailable", "the keyboard receiver changed during local restoration");
                restoredView = true;
            }

            internal void PinEditor(UiaElement editor, Request r)
            {
                string identity = NativeReadStore.Runtime(editor);
                if (String.IsNullOrEmpty(identity) || owner.store.NativeHandle(editor, r) != recipient.Handle ||
                    pinnedEditor != null && pinnedRuntime != identity)
                    throw new Failure("input_unavailable", "the local editor cannot accept the requested input");
                pinnedEditor = editor;
                pinnedRuntime = identity;
            }

            public void Validate(Request r)
            {
                if (document != null && !document.Active && pair == null)
                    NativeWindowDocument.AllowInitialRender(root, r);
                currentRequest = r;
                var original = addressed ? owner.boundary.Address(binding, within, r).Window.Native :
                                           owner.boundary.Validate(binding, within, r).Native;
                if (original.Handle != root.Handle || original.Generation != root.Generation)
                    throw new Failure("stale_target", "the original keyboard window was replaced");
                recipient.Validate();
                if (node != null)
                {
                    if (!shared && !Cell)
                    {
                        var handle = combo == IntPtr.Zero ? recipient.Handle : combo;
                        if (addressed ? !OwnWindow(node, handle, r) :
                            !Equals(NativeUiaBoundary.Property(node.Element, AutomationElement.NativeWindowHandleProperty, r),
                                    handle.ToInt32()))
                            throw new Failure("input_unavailable", "the original element changed its keyboard HWND");
                    }
                    // ValuePattern writability and UIA's enabled hint apply
                    // to provider actions. The addressed HWND handles input
                    // independently, including custom fields and cells.
                }
                NativeInputAccess.RequireWindow(recipient.Handle);
                if (document != null) document.Check(true, r);
                CheckRecipient(r);
            }

            bool QueueMatches()
            {
                if (menuQueue) return OwnsMenu(root.Handle) != false;
                if (document != null)
                    return document.Active ? Native.Focus(root.Handle) == root.Handle :
                        DirectedActivation.CanPrepare(root);
                if (restoredView) return Native.Focus(root.Handle) == recipient.Handle;
                var focus = addressed ? NativeWindowKeyboardFocus.Sample(root.Handle) :
                                        NativeWindowKeyboardFocus.Resolve(root.Handle);
                return focus == recipient.Handle || focus == IntPtr.Zero && (addressed || local != null || WindowOnly || shared);
            }

            public void CheckRecipient(Request r, bool continuingElement = false)
            {
                r.Check();
                if (pinnedEditor != null && (NativeReadStore.Runtime(pinnedEditor) != pinnedRuntime ||
                    !Equals(NativeUiaBoundary.Property(pinnedEditor, AutomationElement.HasKeyboardFocusProperty, r), true)))
                    throw new Failure("input_unavailable", "the local editor no longer receives the original input");
                if (Cell && !node.Element.Accessible.OwnsEditor(node.Element, recipient.Handle))
                    throw new Failure("input_unavailable", "the editor left its original cell");
                if (selectionItem)
                {
                    var host = owner.store.NativeHandle(node.Element, r);
                    if (host != IntPtr.Zero && host != recipient.Handle ||
                        SelectionState(node, r) == false && !ReportsFocus(node, r))
                        throw new Failure("input_unavailable", "the original item left the selection or its keyboard host");
                }
                if (local != null ? !local.Current(r) : shared && !selectionItem && document == null &&
                    !Equals(NativeUiaBoundary.Property(node.Element, AutomationElement.HasKeyboardFocusProperty, r), true))
                    throw new Failure("input_unavailable", "the shared HWND no longer directs keys to the original element");
                if (document != null) document.Check(false, r);
                if (!Native.Inside(root.Handle, recipient.Handle) || (LocalFocusRequired && !QueueMatches()))
                    throw new Failure("input_unavailable", "the original window's local keyboard recipient changed");
                if (combo != IntPtr.Zero && ComboEditor(combo) != recipient.Handle)
                    throw new Failure("input_unavailable", "the selected combination changed its editor");
                var current = NativeCharacterWin32.ClassIdentity(recipient.Handle);
                if (current.Unicode != classes.Unicode || current.NativeClass != classes.NativeClass || current.RealClass != classes.RealClass)
                    throw new Failure("input_unavailable", "the keyboard receiver changed its native message protocol");
                // Do not interleave an optional capability query with the
                // UTF-16 units of a single text element. An editor may still
                // be laying out the first glyph. Lifetime guards stay live.
                if (directEditor)
                {
                    // A sibling tab count says nothing about the selected
                    // document. Use the editor's opaque document identity.
                    // Pin during inspection, compare again at execution and
                    // before every unit. Ordinary caret and text changes in
                    // the same document are independent of this identity.
                    session.Document.Observe(NativeEditorQuery.Document(recipient.Handle, r));
                }
                r.Check();
            }

            uint QueryEdit(uint message, Request request, int limit = 100)
            {
                return (uint)NativeEditorQuery.Scalar(recipient.Handle, message, request, limit);
            }

            public NativeWindowKey PasteKey(Request request)
            {
                if (document == null && !pasteChord) return null;
                IntPtr layout;
                int data = KeyData('V', out layout);
                request.Check();
                return new NativeWindowKey { Code = 'V', Data = data, Modifiers = 2, Characters = "" };
            }

            public string PastePayload(string text, Request request)
            {
                if (!Edit || addressed) return text;
                if (!classes.RichEdit20 || text.Length == 0 || !(text.EndsWith("\r") || text.EndsWith("\n")) ||
                    (NativeSelectionInsertWin32.Style(recipient.Handle) & 4) == 0) return text;
                // RichEdit's rich mode consumes the last paragraph as a fragment terminator.
                uint style = QueryEdit(0x4cd, request) & 1, mode = QueryEdit(0x45a, request) & 3;
                return style == 0 && mode == 2 ? text + "\r\n" : text;
            }

            public Window ClipboardReceiver { get { return recipient; } }
            public string ClipboardSession { get { return pasteChord ? pair.PasteSession :
                document == null ? null : pair.ClipboardSession; } }

            public Func<bool> ObservePaste(Request r)
            {
                if (document != null) return document.ObservePaste(r);
                // WM_PASTE is addressed independently of optional edit
                // queries. A custom receiver need not implement EM_CANPASTE.
                if (!Edit) return null;
                NativeSelectionInsertSelection initial;
                try { initial = NativeSelectionInsertWin32.Selection(recipient.Handle, r); }
                catch (Failure error)
                {
                    if (error.Code != "input_unavailable") throw;
                    initial = null;
                }
                int? originalLength = null;
                if (initial != null && (initial.End > initial.Start || initial.End == 0) && !classes.RichEdit20)
                {
                    try { originalLength = NativeSelectionInsertWin32.TextLength(recipient.Handle, r); }
                    catch (Failure e) { if (e.Code != "input_unavailable") throw; }
                }
                return () => {
                    var until = Math.Min(r.Deadline, Wire.Now + 180);
                    bool missing = false;
                    do
                    {
                        try
                        {
                            root.Validate();
                            recipient.Validate();
                            if (!Native.Inside(root.Handle, recipient.Handle)) return false;
                            var current = NativeSelectionInsertWin32.Selection(recipient.Handle, r);
                            if (initial == null) return false;
                            missing = originalLength.HasValue && (initial.End > initial.Start || originalLength == 0) &&
                                current.Start == initial.Start && current.End == current.Start &&
                                NativePaste.MissingInsertion(initial, originalLength, current,
                                    NativeSelectionInsertWin32.TextLength(recipient.Handle, r));
                            if (!missing && (current.Start != initial.Start || current.End != initial.End)) return true;
                        }
                        catch (Failure) { r.Check(); return false; }
                        if (Wire.Now + 5 >= until)
                        {
                            if (missing) throw new Failure("execution_unknown", originalLength == 0
                                ? "WM_PASTE returned but the editor remained empty; inspect the editor before continuing"
                                : "WM_PASTE removed the selected text without an observed insertion; inspect the editor before continuing");
                            return false;
                        }
                        r.Wait(5);
                    } while (true);
                };
            }

            public Action ObserveEdit(Request r, bool final)
            {
                if (document != null) return document.ObserveEdit(r, final);
                return final || local == null ? null : local.ObserveEdit(r);
            }

            public bool UsesTextRange { get { return !Edit; } }

            public void SelectAll(Request request, Action entering)
            {
                if (document == null) throw new InputProbeUnavailable();
                try
                {
                    document.SelectAll(request, () => {
                        CheckRecipient(request);
                        pair.CheckActivation();
                        entering();
                    });
                }
                catch (COMException) { request.Check(); throw new InputProbeUnavailable(); }
            }

            public void RequireFullSelection(Request r)
            {
                CheckRecipient(r);
                if (document != null)
                {
                    try { document.RequireFullSelection(r); }
                    catch (COMException) { r.Check(); throw new InputProbeUnavailable(); }
                    return;
                }
                int length = NativeSelectionInsertWin32.TextLength(recipient.Handle, r);
                var selection = NativeSelectionInsertWin32.Selection(recipient.Handle, r);
                if (selection.Start != 0 || selection.End != length)
                    throw new Failure("input_unavailable", "the control did not select all its text for replacement");
            }

            public NativeSelectionInsertOffer SelectionInsert(INativeAppInsertPinOwner pin, Request r)
            {
                if (!Edit || !writing || !classes.Edit || combo != IntPtr.Zero) return null;
                try
                {
                    CheckRecipient(r);
                    long style = NativeSelectionInsertWin32.Style(recipient.Handle);
                    bool multiline = (style & 4) != 0;
                    if (multiline || Native.GetForegroundWindow() != root.Handle)
                    {
                        if (pin != null && pin.AppInsertRecipient != null) return null;
                        var mechanism = NativeSelectionInsertMechanism.Resolve(classes, style, multiline);
                        if (mechanism == null) return null;
                        var local = new WindowSelection(this, mechanism, multiline);
                        return new NativeSelectionInsertOffer(local, local.Read(r));
                    }
                    if (pin == null) return null;
                    var sequence = pin.AppInsertRecipient;
                    if (sequence == null)
                    {
                        var state = owner.Read(binding, within, r, true);
                        if (!state.Ready) return null;
                        sequence = owner.CaptureAppInsertRecipient(state, r);
                    }
                    var offer = sequence.OfferSelectionInsert(r);
                    CheckRecipient(r);
                    if (offer != null && pin.AppInsertRecipient == null) pin.CaptureAppInsertRecipient(sequence);
                    return offer;
                }
                catch (COMException) { r.Check(); return null; }
                catch (Failure error)
                {
                    r.Check();
                    if (error.Code != "input_unavailable") throw;
                    return null;
                }
            }

            // The same native editing pipeline owns selection, cancellation,
            // buffer lifetime, uncertainty and non-replay for both scopes.
            sealed class WindowSelection : INativeSelectionInsertSequence
            {
                readonly DirectedReceiver editor;
                readonly NativeSelectionInsertMechanism mechanism;
                readonly bool multiline;
                internal WindowSelection(DirectedReceiver editor, NativeSelectionInsertMechanism mechanism, bool multiline)
                {
                    this.editor = editor;
                    this.mechanism = mechanism;
                    this.multiline = multiline;
                }

                void Validate(Request r)
                {
                    editor.Validate(r);
                    var hwnd = editor.recipient.Handle;
                    if (editor.node != null &&
                        !Equals(NativeUiaBoundary.Property(editor.node.Element, AutomationElement.IsPasswordProperty, r), false))
                        throw new Failure("input_unavailable", "the original native edit may mask input");
                    var current = NativeCharacterWin32.ClassEvidence(hwnd, r);
                    if (!mechanism.Same(NativeSelectionInsertMechanism.Resolve(current,
                        NativeSelectionInsertWin32.Style(hwnd), multiline)))
                        throw new Failure("input_unavailable", "the native selection edit mechanism changed");
                    editor.recipient.Validate();
                    editor.CheckRecipient(r);
                }

                public NativeSelectionInsertState Read(Request r)
                {
                    Validate(r);
                    return new NativeSelectionInsertState {
                        Role = "Edit", Enabled = true, Writable = true, Eligible = true, Ready = true,
                        Selection = NativeSelectionInsertWin32.Selection(editor.recipient.Handle, r)
                    };
                }

                public void ValidateFinal(NativeSelectionInsertState state, Request r) { Validate(r); }
                public IDisposable CreateBuffer(string text) { return NativeSelectionInsertWin32.CreateBuffer(text); }
                public NativeSelectionInsertSendResult Send(IDisposable buffer, int timeoutMs)
                { return NativeSelectionInsertWin32.Send(editor.recipient.Handle, buffer, timeoutMs); }
            }

            public NativeWindowKey Shortcut(EditorChord key, Request r)
            {
                if (addressed) return null;
                // A posted key can outlive the projected keyboard state.
                // A known edit or the queue's own receiver can handle
                // synchronous navigation and translate the selection using
                // its own bindings. No host-specific command is required.
                bool project = (key.Navigation || key.Printable) &&
                    (!key.Plain || DirectedQueueState.ForegroundModifiers) &&
                    Native.GetForegroundWindow() != root.Handle && (Edit || QueueMatches());
                int modifiers = key.Modifiers;
                if (project || document != null && modifiers != 0 && key.Printable)
                {
                    IntPtr layout;
                    int data = KeyData(key.Code, out layout);
                    // Only text keys translate a CHAR. A Ctrl+letter command
                    // must not insert a second, literal character.
                    if (key.Printable) return SynchronousKey(key.Code, data, layout, modifiers, r);
                    r.Check();
                    return new NativeWindowKey { Code = key.Code, Data = data, Characters = "", Modifiers = modifiers };
                }
                if (key.Printable) return null;
                if (shared) return null;
                if (directEditor)
                {
                    // Keep the host's plain-key routing while its queue can
                    // deliver a neutral key to exactly this editor.
                    if (key.Plain && QueueMatches() && !DirectedQueueState.ForegroundModifiers) return null;
                    return ScintillaInput.Resolve(key, message => QueryEdit(message, r));
                }
                if (!classes.Unicode || !key.Control || key.Shift) return null;
                ushort code = key.Code;
                if (classes.RichEdit20 && (code == 'Z' || code == 'Y'))
                {
                    // Use the editor's own undo units. A Ctrl character alone
                    // is ignored by these controls and a value setter would
                    // destroy their undo/redo history.
                    bool undo = code == 'Z';
                    CheckRecipient(r);
                    if ((NativeSelectionInsertWin32.Style(recipient.Handle) & 0x800) != 0 ||
                        QueryEdit(undo ? 0x00c6u : 0x0455u, r) == 0) return null; // EM_CANUNDO, EM_CANREDO
                    return new NativeWindowKey { EditCommand = undo ? 0x0304u : 0x0454u };
                }
                if (!classes.Edit || (code != 'A' && code != 'Z')) return null;
                if (code == 'Z' && (NativeSelectionInsertWin32.Style(recipient.Handle) & 0x800) != 0) return null;
                IntPtr editLayout;
                int editData = KeyData(code, out editLayout);
                r.Check();
                return NativeWindowKey.EditShortcut(17, code, editData);
            }

            public int KeyData(ushort code)
            {
                IntPtr layout;
                return KeyData(code, out layout);
            }

            int KeyData(ushort code, out IntPtr layout)
            {
                uint pid;
                layout = GetKeyboardLayout(Native.GetWindowThreadProcessId(recipient.Handle, out pid));
                uint scan = MapVirtualKeyEx(code, 4, layout); // MAPVK_VK_TO_VSC_EX includes the E0 prefix.
                return 1 | (int)(scan & 255) << 16 | ((scan & 0xff00) == 0xe000 ? 1 << 24 : 0);
            }

            bool PlainKeyQueueReady()
            {
                // QueueMatches also accepts an empty focus sample for a bound
                // address. Only a competing receiver rules out that queue.
                if (addressed && (writing || document != null)) return false;
                // A posted key can inherit Shift from foreground typing. Use
                // the synchronous modifier projection when that matters.
                return QueueMatches() && (menuQueue || !DirectedQueueState.ForegroundModifiers);
            }

            public NativeWindowKey ResolveKey(ushort code, Request r)
            {
                IntPtr layout;
                int data = KeyData(code, out layout);
                if (menuQueue) return new NativeWindowKey { Code = code, Data = data, Characters = "", Queued = true };
                // Keep ordinary document keys, including CHAR and UP,
                // inside local activation. Even a posted printable key
                // can edit successfully but lose its release on blur.
                // Dialog navigation and function keys may need a pump.
                bool needsQueue = code >= 112 && code <= 135 || document == null &&
                    (!Edit || code == 9 || code == 27 ||
                     code == 13 && (NativeSelectionInsertWin32.Style(recipient.Handle) & 4) == 0);
                if (needsQueue && PlainKeyQueueReady())
                    return new NativeWindowKey { Code = code, Data = data, Characters = "", Queued = true };
                return SynchronousKey(code, data, layout, 0, r);
            }

            public NativeWindowKey DirectAfterQueueRejection(NativeWindowKey key, Request request)
            {
                if (menuQueue || document != null || writing || pasteChord) return null;
                FinishInput();
                Validate(request);
                if (!QueueMatches() || OwnsMenu(root.Handle) == true) return null;
                // Without TranslateMessage the sender owes any WM_CHAR too.
                IntPtr layout;
                int data = KeyData(key.Code, out layout);
                return SynchronousKey(key.Code, data, layout, 0, request);
            }

            static NativeWindowKey SynchronousKey(ushort code, int data, IntPtr layout, int modifiers, Request r)
            {
                string chars = "";
                if (code == 8 || code == 13) chars = ((char)code).ToString();
                else if (EditorChord.IsPrintable(code))
                {
                    var state = new byte[256];
                    QueueModifiers.Project(state, modifiers);
                    state[0x14] = (byte)(GetKeyState(0x14) & 1);
                    var output = new StringBuilder(8);
                    // The non-mutating translation flag preserves the user's pending dead-key state.
                    int count = ToUnicodeEx(code, (uint)(data >> 16) & 255, state, output, output.Capacity, 4, layout);
                    chars = NativeWindowKey.Translation(output, count);
                }
                r.Check();
                return new NativeWindowKey { Code = code, Data = data, Characters = chars, Modifiers = modifiers };
            }

            public INativeWindowKeyboardReceiver PrepareReceiver(string kind, bool messageLoopKey, Request request,
                                                                 KeyboardPreparation trace)
            {
                if (menuQueue || node != null && !selectionItem) return this;
                // Window input follows the visible document. A minimized frame,
                // or a tab opened while it was minimized, can leave the previous
                // editor focused. Restore and retarget before the first message.
                if (node == null)
                {
                    bool rebound = false;
                    if (!Native.IsWindowVisible(root.Handle) || Native.IsIconic(root.Handle))
                    {
                        trace.Enter("ShowWindowAsync");
                        NativeWindowDocument.Reveal(root, request);
                        trace.Acknowledge();
                        rebound = true;
                    }
                    NativeWindowDocument current = null;
                    if (rebound)
                    {
                        current = NativeWindowDocument.Find(owner.store, root, request);
                        double until = Math.Min(request.Deadline, Wire.Now + 500);
                        while (current == null && Wire.Now < until)
                        {
                            request.Wait(20);
                            current = NativeWindowDocument.Find(owner.store, root, request);
                        }
                    }
                    if (current != null && current.NeedsFocus(owner.store, request))
                    {
                        trace.Enter("UIA.SetFocus");
                        current.Focus(request);
                        trace.Acknowledge();
                        Native.NoteVisualInput();
                        rebound = true;
                    }
                    // The receiver was bound while the frame was concealed.
                    // Rebind on the visible window, then prepare that receiver.
                    // Returning it unprepared skips the background focus restore.
                    if (rebound)
                    {
                        var next = owner.ResolveKeyboard(binding, within, kind, session, request);
                        var prepared = next as INativeWindowKeyboardPreparation;
                        if (prepared != null && next != this)
                            return prepared.PrepareReceiver(kind, messageLoopKey, request, trace);
                        return next;
                    }
                }
                if (Wire.Now + 250 >= request.Deadline) return this;
                // A remembered child can receive WM_CHAR while the frame's
                // message loop still has no live local focus. Let the
                // original frame restore that focus once, before any DOWN.
                // Keep a usable address when preparation has no effect.
                if (!selectionItem && !WindowOnly && (!messageLoopKey || document != null || local != null ||
                    pinnedEditor != null || !DirectedActivation.NeedsFocus(root.Handle, true))) return this;
                // The root may restore the application's local child without
                // UIA. No child is picked by class, title or enumeration order.
                root.Validate();
                NativeInputAccess.RequireWindow(root.Handle);
                if (kind == "key" && (selectionItem || DirectedActivation.NeedsFocus(root.Handle, true)))
                    owner.PrepareSelection(binding, within, root, node, request, trace);
                if (DirectedActivation.NeedsFocus(root.Handle, true))
                {
                    try
                    {
                        NotifySource(root.Handle, request, trace);
                        if (Wire.Now + 250 < request.Deadline)
                            DirectedActivation.RestoreEditor(root, request, trace);
                    }
                    catch (Failure error)
                    {
                        request.Check();
                        trace.CheckOwnership();
                        if (error.Code != "execution_unknown" && !NativePointerProperty.OptionalFailure(error)) throw;
                        // Only a focus notification was in flight. No key,
                        // text, paste or selection has been submitted.
                    }
                }
                trace.CheckOwnership();
                root.Validate();
                // Only App follows a restored child. A selected Element keeps
                // its own host and rechecks membership before the first DOWN.
                if (selectionItem || !WindowOnly && NativeWindowKeyboardFocus.Sample(root.Handle) == IntPtr.Zero)
                    return this;
                return owner.Address(binding, within, kind, pasteChord, request);
            }

            // The paste chord shares the input owner's clipboard backup.
            // Reserving that owner need not send an activation notification.
            public bool RequiresActivation { get { return document != null || pasteChord; } }

            public void Activate(NativeWindowKey key, Request request, Action<string> entering)
            {
                CheckRecipient(request);
                pair = new DirectedInputClient(owner.pair, (string)binding["surface"], root, recipient);
                if (pasteChord)
                {
                    pair.Keyboard(key, request);
                    return;
                }
                pair.Activate(key, request, () => entering("WM_ACTIVATE"));
                if (pair.Repositioned) entering("SetWindowPos");
                document.Activated(writing, key, request, pair, entering);
            }

            public void FinishInput()
            {
                if (pair != null && !pair.Cancel(currentRequest))
                    throw new Failure("execution_unknown", "the directed keyboard reservation did not close");
            }

            public Action PrepareTabNavigation(NativeWindowKey key, Request request, KeyboardPreparation trace)
            {
                if (node != null || menuQueue || recipient.Handle != root.Handle || Native.GetForegroundWindow() == root.Handle ||
                    Native.Focus(root.Handle) != root.Handle || Wire.Now + 250 >= request.Deadline) return null;
                return PrepareNavigation(root, key, request, trace);
            }

            public void Reserve(NativeWindowKey key, Request request)
            {
                CheckRecipient(request);
                if (pasteChord || document != null && document.Active) return;
                pair = new DirectedInputClient(owner.pair, (string)binding["surface"], root, recipient);
                pair.Keyboard(key, request);
                currentRequest = request;
            }

            public bool AcceptsUnicodeText(Request request)
            {
                // WM_UNICHAR + UNICODE_NOCHAR queries the protocol without
                // editing the control. Never spend the last send budget on it.
                request.Check();
                if (request.Deadline - Wire.Now < 300) return false;
                recipient.Validate();
                UIntPtr supported;
                bool replied = Native.SendMessageTimeoutRaw(recipient.Handle, 0x0109, new IntPtr(0xffff),
                    IntPtr.Zero, 1 | 2 | 32, 30, out supported) != IntPtr.Zero;
                request.Check();
                return replied && supported.ToUInt64() == 1;
            }

            public void Send(uint message, int value, int data, Action validate, Func<int> ready,
                             bool queued, Action entering)
            {
                // UIA checks can re-enter the application. Keep their HWND
                // lifetime check last. A shared Scintilla view instead needs
                // the current document check AFTER the two process queries.
                if (!directEditor) validate();
                // Cleanup remains bound to the original live HWND.
                root.Validate();
                recipient.Validate();
                if (!Native.Inside(root.Handle, recipient.Handle))
                    throw new Failure("stale_target", "the keyboard recipient left its window");
                if (directEditor) validate();
                if (queued && message == 0x100 && !PlainKeyQueueReady())
                    throw new DirectedNotSent("input_unavailable", "the original queue cannot deliver the plain key");
                // Process and queue lookups can outlive the foreground that
                // authorized this unit. Sample ownership after those waits.
                bool down = message == 0x100 || message == 0x104;
                bool up = message == 0x101 || message == 0x105;
                if (document != null && !up) pair.CheckActivation();
                int timeout = ready();
                if (down || up)
                {
                    try
                    {
                        if (down) pair.Press(timeout, currentRequest);
                        else pair.Up(timeout, currentRequest);
                    }
                    catch (Failure error)
                    {
                        if (error.Code == "execution_unknown" && !(error is DirectedNotSent)) entering();
                        throw;
                    }
                    entering();
                    if (!queued) Native.NoteVisualInput();
                    return;
                }
                if (queued)
                {
                    if (!PostMessage(recipient.Handle, message, new IntPtr(value), new IntPtr(data)))
                        throw new Failure("input_unavailable", "the original key queue rejected the message");
                    entering();
                    return;
                }
                UIntPtr reply;
                entering();
                if (Native.SendMessageTimeoutRaw(recipient.Handle, message, new IntPtr(value), new IntPtr(data),
                                                 1 | 2 | 32, (uint)timeout, out reply) == IntPtr.Zero)
                    throw new Failure("execution_unknown", "the original control did not acknowledge the keyboard message");
                Native.NoteVisualInput();
            }
        }
    }
}
