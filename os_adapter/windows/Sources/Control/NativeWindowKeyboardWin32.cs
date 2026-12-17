// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeUiaKeyboard : INativeWindowKeyboardProvider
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

        static bool InactiveThread(IntPtr handle, bool requireNoCaret)
        {
            uint pid;
            uint thread = Native.GetWindowThreadProcessId(handle, out pid);
            var foreground = Native.GetForegroundWindow();
            var gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            return thread != 0 && foreground != IntPtr.Zero &&
                   thread != Native.GetWindowThreadProcessId(foreground, out pid) &&
                   Native.GenerationTrackingAvailable && Native.IsWindowEnabled(handle) && Native.IsWindowVisible(handle) &&
                   Native.GetGUIThreadInfo(thread, ref gui) && gui.Active == IntPtr.Zero && gui.Focus == IntPtr.Zero &&
                   gui.Capture == IntPtr.Zero && gui.MenuOwner == IntPtr.Zero && gui.MoveSize == IntPtr.Zero &&
                   (!requireNoCaret || gui.Caret == IntPtr.Zero);
        }

        static void NotifySource(IntPtr handle, Request request, Action entering, Action acknowledged)
        {
            UIntPtr ignored;
            entering();
            if (Native.SendMessageTimeoutRaw(handle, 7, IntPtr.Zero, IntPtr.Zero, 1 | 2 | 32,
                (uint)Math.Max(1, Math.Min(250, request.Deadline - Wire.Now)), out ignored) == IntPtr.Zero)
                throw new Failure("execution_unknown", "the original window did not acknowledge local focus preparation");
            acknowledged();
            request.Check();
        }

        static bool ColdEditorHost(IntPtr root)
        {
            return !Native.IsIconic(root) && NativeWindowKeyboardFocus.Resolve(root) == IntPtr.Zero &&
                   InactiveThread(root, true);
        }

        KeyboardOffer RestoreEditorOffer(NativeWindowRecord window, Dictionary<string, object> target, string[] within,
                                         string kind, string key, KeyboardSession session, Request r)
        {
            var root = window.Native;
            if (target["node"] != null || session.Prepared != null || !ColdEditorHost(root.Handle)) return null;
            var original = NativeEditorQuery.InactiveViews(root, key, r);
            if (original.Count == 0) return null;
            return new KeyboardOffer { Restore = (request, entering, acknowledged) => {
                NativeUiaBoundary.SameWindow(window, boundary.Validate(target, within, request), request);
                NativeInputAccess.RequireWindow(root.Handle);
                var eligible = NativeEditorQuery.InactiveViews(root, key, request, original);
                root.Validate();
                if (eligible.Count == 0 || !ColdEditorHost(root.Handle))
                    throw new Failure("input_unavailable", "the inactive editor host changed before preparation");
                NotifySource(root.Handle, request, entering, acknowledged);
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

        // WPF and Scintilla both interpret queued keydowns using live
        // modifiers. Never release the user's modifier to make a key fit.
        static void RequirePlainQueueKey()
        {
            if (DirectedQueueState.ForegroundModifiers)
                throw new Failure("input_unavailable", "held modifiers can change the queued key");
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

        public INativeWindowKeyboardReceiver ResolveKeyboard(Dictionary<string, object> binding, string[] within,
                                                              string kind, KeyboardSession session, Request r)
        {
            var window = boundary.Validate(binding, within, r);
            var root = window.Native;
            var node = binding["node"] == null ? null : store.Node((string)binding["node"], (string)binding["surface"], r);
            IntPtr receiver;
            bool shared = false;
            NativeWindowLocalEditor local = null;
            NativeWindowDocument document = null;
            bool allowDocument = pair != null && (kind == "paste" || session != null &&
                (kind == "insert" || kind == "key" || kind == "replace" && node != null));
            if (node == null)
            {
                receiver = NativeWindowKeyboardFocus.Resolve(root.Handle);
                if (receiver == IntPtr.Zero || receiver == root.Handle)
                {
                    local = NativeWindowLocalEditor.Find(store, root.Handle, null, r);
                    if (local != null) receiver = root.Handle;
                    else if (allowDocument &&
                             Native.BackgroundDocumentSource(root.Handle) && !Native.IsIconic(root.Handle) &&
                             InactiveThread(root.Handle, false))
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
                var exact = receiver == IntPtr.Zero ? null : UiaElement.FromHandle(receiver);
                shared = exact == null || NativeReadStore.Runtime(exact) != node.Runtime;
                if (shared)
                {
                    receiver = NativeWindowKeyboardFocus.Resolve(root.Handle);
                    var host = store.NativeHandle(node.Element, r);
                    if (allowDocument &&
                        Native.BackgroundDocumentSource(root.Handle) && !Native.IsIconic(root.Handle) &&
                        InactiveThread(root.Handle, false))
                        document = NativeWindowDocument.ForEditor(store, root, node, host, r);
                    if (document != null) receiver = root.Handle;
                    else if (!Equals(NativeUiaBoundary.Property(node.Element, AutomationElement.HasKeyboardFocusProperty, r), true))
                    {
                        local = NativeWindowLocalEditor.Find(store, host, node, r);
                        if (local == null)
                            throw new Failure("input_unavailable", "the selected element is not the shared host's active editor");
                        if (receiver == IntPtr.Zero) receiver = host;
                    }
                    if (receiver == IntPtr.Zero || document == null && !NativeKeyboardRoute.Contains(root.Handle, host, receiver, true))
                        throw new Failure("input_unavailable", "the shared keyboard HWND cannot be bound to the selected element");
                }
            }
            // Missing child focus does not invalidate an App shortcut.
            // Do not guess a child or redirect an Element to its parent.
            bool windowOnly = receiver == IntPtr.Zero && node == null && kind == "key" && session != null;
            if (windowOnly) receiver = root.Handle;
            if (receiver == IntPtr.Zero || !Native.Inside(root.Handle, receiver))
                throw new Failure("input_unavailable", "the window has no known local keyboard receiver; address the intended Element or explicitly use Computer for global input");
            if (!Native.GenerationTrackingAvailable)
                throw new Failure("input_unavailable", "the original keyboard recipient lifetime cannot be tracked");
            IntPtr combo = IntPtr.Zero;
            if (!shared && node != null && Equals(NativeUiaBoundary.Property(node.Element, AutomationElement.ControlTypeProperty, r),
                                                  ControlType.ComboBox))
            {
                var editor = ComboEditor(receiver);
                if (editor == IntPtr.Zero && kind != "key")
                    throw new Failure("input_unavailable", "the selected combination has no editable child");
                if (editor != IntPtr.Zero)
                {
                    combo = receiver;
                    receiver = editor;
                }
            }
            var classes = NativeCharacterWin32.ClassEvidence(receiver, r);
            if (kind == "replace" && document != null) document.RequireRange(r);
            if (kind != "key" && !classes.Unicode ||
                kind == "replace" && document == null && (shared || !(classes.Edit || classes.RichEdit20)))
                throw new Failure("input_unavailable", "the receiver does not support the required addressed text edit");
            var result = new DirectedReceiver(this, binding, within, root, receiver, node, classes, kind != "key",
                                               shared, combo, local, session, document, windowOnly);
            // After Tab the native HWND can remain identical even when the WPF
            // editor changes. Pin the receiver the framework actually reports.
            if (!windowOnly && session != null && node == null && receiver == root.Handle && local == null &&
                Native.WpfSource(receiver) && Native.GetForegroundWindow() != receiver)
            {
                var focused = LocalTextBox(window, true, r, kind == "insert");
                if (focused != null) result.PinEditor(focused, r);
            }
            return result;
        }

        sealed class DirectedReceiver : INativeWindowKeyboardReceiver, INativeWindowKeyboardPair, INativeWindowSelectionInsert,
                                        INativeWindowPasteReceiver, INativeWindowShortcut, INativeWindowTextContinuation,
                                        INativeClipboardWindow, INativeWindowActivation, INativeWindowRangeReplacement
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
            readonly bool writing, shared, directEditor, wpf;
            readonly KeyboardSession session;
            Dictionary<IntPtr, long> tabStrips;
            bool restoredView;
            UiaElement pinnedEditor;
            internal UiaElement PinnedEditor { get { return pinnedEditor; } }
            string pinnedRuntime;
            bool Cell { get { return node != null && node.Element.Accessible != null && node.Element.Accessible.IsCell; } }
            bool LocalFocusRequired { get { return node == null || shared || Cell; } }
            public bool WindowOnly { get; private set; }
            bool Edit { get { return !shared && (classes.Edit || classes.RichEdit20); } }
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
                                    bool windowOnly)
            {
                WindowOnly = windowOnly;
                this.document = document;
                this.session = session;
                directEditor = session != null && !shared && ScintillaInput.Matches(classes);
                wpf = session != null && Native.WpfSource(receiver);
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
                    pinnedEditor != null && pinnedRuntime != identity ||
                    writing && ReadOnly(editor, ValuePattern.Pattern, r) != false)
                    throw new Failure("input_unavailable", "the local editor cannot accept the requested input");
                pinnedEditor = editor;
                pinnedRuntime = identity;
            }

            public void Validate(Request r)
            {
                currentRequest = r;
                var original = owner.boundary.Validate(binding, within, r).Native;
                if (original.Handle != root.Handle || original.Generation != root.Generation)
                    throw new Failure("stale_target", "the original keyboard window was replaced");
                recipient.Validate();
                if (node != null)
                {
                    if (!shared && !Cell)
                    {
                        var raw = NativeUiaBoundary.Property(node.Element, AutomationElement.NativeWindowHandleProperty, r);
                        if (!(raw is int) || new IntPtr((int)raw) != (combo == IntPtr.Zero ? recipient.Handle : combo))
                            throw new Failure("input_unavailable", "the original element changed its keyboard HWND");
                    }
                    if (Cell && !Edit)
                        throw new Failure("input_unavailable", "the cell editor has no native edit protocol");
                    if (Equals(NativeUiaBoundary.Property(node.Element, AutomationElement.IsEnabledProperty, r), false))
                        throw new Failure("input_unavailable", "the selected control is disabled");
                    if (writing && !Cell)
                    {
                        var state = new NativeKeyboardState();
                        ReadTextCapability(node.Element, state, r, false);
                        if (state.TextWritable == false || !Edit && state.TextWritable != true &&
                            !directEditor)
                            throw new Failure("input_unavailable", "the selected control reports that it is read-only");
                    }
                }
                NativeInputAccess.RequireWindow(recipient.Handle);
                if (document != null) document.Check(true, r);
                if (directEditor) tabStrips = NativeEditorQuery.TabStrips(root.Handle, recipient.Handle, r);
                CheckRecipient(r);
            }

            bool QueueMatches()
            {
                if (document != null)
                    return document.Active ? Native.Focus(root.Handle) == root.Handle :
                        Native.BackgroundDocumentSource(root.Handle) && InactiveThread(root.Handle, false);
                if (restoredView) return Native.Focus(root.Handle) == recipient.Handle;
                var focus = NativeWindowKeyboardFocus.Resolve(root.Handle);
                return focus == recipient.Handle || focus == IntPtr.Zero && (local != null || WindowOnly);
            }

            public void CheckRecipient(Request r, bool continuingElement = false)
            {
                r.Check();
                if (pinnedEditor != null && (NativeReadStore.Runtime(pinnedEditor) != pinnedRuntime ||
                    !Equals(NativeUiaBoundary.Property(pinnedEditor, AutomationElement.HasKeyboardFocusProperty, r), true) ||
                    !continuingElement && (!Equals(NativeUiaBoundary.Property(pinnedEditor, AutomationElement.IsEnabledProperty, r), true) ||
                        writing && ReadOnly(pinnedEditor, ValuePattern.Pattern, r) == true)))
                    throw new Failure("input_unavailable", "the local editor no longer receives the original input");
                if (Cell && !node.Element.Accessible.OwnsEditor(node.Element, recipient.Handle))
                    throw new Failure("input_unavailable", "the editor left its original cell");
                if (local != null ? !local.Current(r) : shared && document == null &&
                    !Equals(NativeUiaBoundary.Property(node.Element, AutomationElement.HasKeyboardFocusProperty, r), true))
                    throw new Failure("input_unavailable", "the shared HWND no longer directs keys to the original element");
                if (document != null) document.Check(false, r);
                else if (writing && node == null && local == null && Native.BackgroundDocumentSource(recipient.Handle) &&
                    Native.Focus(root.Handle) != recipient.Handle)
                    throw new Failure("input_unavailable", "the inactive document has no live text receiver; its frame can acknowledge undelivered characters");
                if (!Native.Inside(root.Handle, recipient.Handle) || (LocalFocusRequired && !QueueMatches()))
                    throw new Failure("input_unavailable", "the original window's local keyboard recipient changed");
                if (combo != IntPtr.Zero && (ComboEditor(combo) != recipient.Handle || !Native.IsWindowEnabled(combo)))
                    throw new Failure("input_unavailable", "the selected combination changed its editor");
                if (!Native.IsWindowEnabled(root.Handle) || !Native.IsWindowEnabled(recipient.Handle))
                    throw new Failure("input_unavailable", "the keyboard receiver is disabled");
                var current = NativeCharacterWin32.ClassIdentity(recipient.Handle);
                if (current.Unicode != classes.Unicode || current.NativeClass != classes.NativeClass || current.RealClass != classes.RealClass)
                    throw new Failure("input_unavailable", "the keyboard receiver changed its native message protocol");
                // Do not interleave an optional capability query with the
                // UTF-16 units of a single text element. An editor may still
                // be laying out the first glyph. Lifetime guards stay live.
                if (directEditor)
                {
                    bool readOnly = writing && !continuingElement && QueryEdit(2140, r, 250) != 0;
                    if (!continuingElement) NativeEditorQuery.CheckTabs(tabStrips, recipient.Handle, r);
                    // Pin during inspection, compare again at execution and
                    // before every unit. Ordinary caret and text changes in
                    // the same document are independent of this identity.
                    session.Document.Observe(NativeEditorQuery.Document(recipient.Handle, r));
                    if (readOnly) throw new Failure("input_unavailable", "the original editor is read-only");
                }
                if (writing && Edit && (NativeSelectionInsertWin32.Style(recipient.Handle) & 0x800) != 0)
                    throw new Failure("input_unavailable", "the native edit is read-only");
                r.Check();
            }

            uint QueryEdit(uint message, Request request, int limit = 100)
            {
                return (uint)NativeEditorQuery.Scalar(recipient.Handle, message, request, limit);
            }

            public NativeWindowKey PasteKey(Request request)
            {
                if (document == null) return null;
                // Asynchronous readers can consume a *restored* value.
                // Avoid changing local focus if this route is already ineligible.
                NativeClipboardWin32.RequireEmptyForDocument();
                IntPtr layout;
                int data = KeyData('V', out layout);
                request.Check();
                return new NativeWindowKey { Code = 'V', Data = data, Modifiers = 2, Characters = "" };
            }

            public string PastePayload(string text, Request request)
            {
                if (document != null) return text;
                if (!Edit)
                    throw new Failure("input_unavailable", "the control does not establish the native edit paste protocol");
                if (!classes.RichEdit20 || text.Length == 0 || !(text.EndsWith("\r") || text.EndsWith("\n")) ||
                    (NativeSelectionInsertWin32.Style(recipient.Handle) & 4) == 0) return text;
                // RichEdit's rich mode consumes the last paragraph as a fragment terminator.
                uint style = QueryEdit(0x4cd, request) & 1, mode = QueryEdit(0x45a, request) & 3;
                if (mode != 1 && mode != 2)
                    throw new Failure("input_unavailable", "the original rich editor text mode is unknown");
                return style == 0 && mode == 2 ? text + "\r\n" : text;
            }

            public Window ClipboardReceiver { get { return recipient; } }
            public string ClipboardSession { get { return document == null ? null : pair.ClipboardSession; } }

            public Func<bool> ObservePaste(Request r)
            {
                if (document != null) return document.ObservePaste(r);
                // The actual Unicode payload is now available. Ask a rich
                // editor about that format only, while it is still ours.
                if (classes.RichEdit20)
                {
                    uint ready;
                    double until = Math.Min(r.Deadline, Wire.Now + 100);
                    do
                    {
                        CheckRecipient(r);
                        UIntPtr response;
                        if (Native.SendMessageTimeoutRaw(recipient.Handle, 0x0432, new IntPtr(13), IntPtr.Zero,
                            2 | 32, (uint)Math.Max(1, until - Wire.Now), out response) == IntPtr.Zero)
                            throw new Failure("input_unavailable", "the rich editor could not confirm paste availability");
                        ready = (uint)response.ToUInt64(); // EM_CANPASTE(CF_UNICODETEXT)
                        if (ready != 0) break;
                        if (Wire.Now + 5 >= until)
                            throw new Failure("input_unavailable", "the rich editor cannot paste the published Unicode text");
                        r.Wait(5);
                    } while (true);
                }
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

            public Action ObserveEdit(Request r)
            {
                if (document != null) return document.ObserveEdit(r);
                return local == null ? null : local.ObserveEdit(r);
            }

            public bool UsesTextRange { get { return document != null; } }

            public void SelectAll(Request request, Action entering)
            {
                document.SelectAll(request, () => {
                    CheckRecipient(request);
                    pair.CheckActivation();
                    entering();
                });
            }

            public void RequireFullSelection(Request r)
            {
                CheckRecipient(r);
                if (document != null)
                {
                    document.RequireFullSelection(r);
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

            public NativeWindowKey Shortcut(EditorChord key, bool virtualInput, Request r)
            {
                // A posted key can outlive the projected keyboard state.
                // A known edit or the queue's own receiver can handle
                // synchronous navigation and translate the selection using
                // its own bindings. No host-specific command is required.
                bool project = virtualInput && (key.Navigation || key.Printable) &&
                    (!key.Plain || DirectedQueueState.ForegroundModifiers) &&
                    Native.GetForegroundWindow() != root.Handle && (Edit || QueueMatches());
                int modifiers = key.Modifiers;
                if (project || virtualInput && document != null && modifiers != 0 && key.Printable)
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
                if (virtualInput && directEditor)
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

            public NativeWindowKey ResolveKey(ushort code, Request r)
            {
                IntPtr layout;
                int data = KeyData(code, out layout);
                // Keep ordinary document keys, including CHAR and UP,
                // inside local activation. Even a posted printable key
                // can edit successfully but lose its release on blur.
                // Dialog navigation and function keys may need a pump.
                bool needsQueue = code >= 112 && code <= 123 || document == null &&
                    (!Edit || code == 9 || code == 27 ||
                     code == 13 && (NativeSelectionInsertWin32.Style(recipient.Handle) & 4) == 0);
                if (needsQueue)
                {
                    if (wpf || directEditor || document != null) RequirePlainQueueKey();
                    if (!QueueMatches())
                        throw new Failure("input_unavailable", "this key needs the original control to be its window's message-loop receiver");
                    return new NativeWindowKey { Code = code, Data = data, Characters = "", Queued = true };
                }
                return SynchronousKey(code, data, layout, 0, r);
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
                    if (count <= 0)
                        throw new Failure("input_unavailable", "the target layout needs a composed key sequence");
                    chars = output.ToString(0, count);
                }
                r.Check();
                return new NativeWindowKey { Code = code, Data = data, Characters = chars, Modifiers = modifiers };
            }

            public bool RequiresActivation { get { return document != null; } }

            public void Activate(NativeWindowKey key, Request request, Action<string> entering)
            {
                CheckRecipient(request);
                pair = new DirectedInputClient(owner.pair, (string)binding["surface"], root, recipient);
                pair.Activate(key, request, () => entering("WM_ACTIVATE"));
                document.Activated(writing, key, request, pair, entering);
            }

            public void Deactivate() { if (pair != null) pair.Cancel(currentRequest); }

            public void Reserve(NativeWindowKey key, Request request)
            {
                CheckRecipient(request);
                if (document != null && document.Active) return;
                pair = new DirectedInputClient(owner.pair, (string)binding["surface"], root, recipient);
                pair.Keyboard(key, request);
                currentRequest = request;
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
                if (queued && message == 0x100)
                {
                    if (!QueueMatches())
                        throw new Failure("input_unavailable", "the original key queue's receiver changed");
                    if (wpf || directEditor || document != null) RequirePlainQueueKey();
                }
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
                        if (error.Code == "execution_unknown") entering();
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
