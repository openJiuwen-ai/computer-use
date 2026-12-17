// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;

namespace ComputerUse.Windows
{
    // A projection of a complete NativeKeys chord for one control. Never
    // drop a modifier to obtain a match or stage one for a posted command.
    internal sealed class EditorChord
    {
        internal readonly bool Control, Shift;
        internal readonly ushort Code;
        internal bool Plain { get { return !Control && !Shift; } }

        internal bool Navigation { get { return IsNavigation(Code); } }
        internal bool Printable { get { return !Control && IsPrintable(Code); } }

        // Only keys expressible by NativeKeys. Resolve the character from
        // the receiver's layout, never from the spelling of the key chord.
        internal static bool IsPrintable(int code)
        {
            return code == 32 || code >= '0' && code <= '9' || code >= 'A' && code <= 'Z' ||
                   code >= 0xba && code <= 0xc0 || code >= 0xdb && code <= 0xde;
        }

        static bool IsNavigation(int code)
        {
            // VK_PRIOR through VK_DOWN are non-printing navigation keys.
            // The receiver decides how a page, line or selection moves.
            return code >= 0x21 && code <= 0x28;
        }

        // One modifier contract shared by the keyboard planner and
        // the independent synchronous sender. Never omit a modifier.
        internal static bool CanBorrow(int code, int modifiers, bool document)
        {
            if (modifiers <= 0 || modifiers > 3) return false;
            return IsNavigation(code) || modifiers == 1 && IsPrintable(code) ||
                   document && modifiers == 2 && (code == 'A' || code == 'Z' || code == 'Y' || code == 'V');
        }

        internal int Modifiers(bool document)
        {
            int mask = (Control ? 2 : 0) | (Shift ? 1 : 0);
            return CanBorrow(Code, mask, document) ? mask : 0;
        }

        EditorChord(ushort code, bool control, bool shift)
        {
            Code = code;
            Control = control;
            Shift = shift;
        }

        internal static EditorChord From(NativeKeyEvent[] chord)
        {
            int last = chord.Length / 2 - 1;
            if (last < 0 || last == 0 && !IsNavigation(chord[0].Code) && !IsPrintable(chord[0].Code)) return null;
            bool control = false, shift = false;
            for (int i = 0; i < last; i++)
            {
                if (chord[i].Code == 17) control = true;
                else if (chord[i].Code == 16) shift = true;
                else return null;
            }
            return new EditorChord(chord[last].Code, control, shift);
        }
    }

    // SCI_GETDOCPOINTER identifies the current document even when a host
    // reuses its editor HWND for multiple tabs. Opaque equality only: never
    // dereference, retain beyond the receiver or expose in the wire protocol.
    internal struct ScintillaDocument
    {
        ulong original;
        internal void Observe(ulong current)
        {
            if (original != 0 && current != original)
                throw new Failure("stale_target", "the original editor changed its document");
            original = current;
        }
    }

    // A window-addressed edit has no atomic "if this document" operation.
    // A sibling tab control surrounding the view, or a strip flush with it,
    // can switch the document between SCI_GETDOCPOINTER and WM_CHAR. A tab
    // in another pane or a tab owning distinct child views is not evidence.
    internal static class ScintillaTabs
    {
        internal static bool Matches(NativeCharacterClassEvidence evidence)
        {
            return evidence.StandardClassIndex == 65536 + 15 || evidence.StandardClassIndex == 0 &&
                String.Equals(evidence.NativeClass, "SysTabControl32", StringComparison.OrdinalIgnoreCase) &&
                String.Equals(evidence.RealClass, "SysTabControl32", StringComparison.OrdinalIgnoreCase);
        }

        internal static bool CoversView(Rectangle tabs, Rectangle view)
        {
            if (view.Width <= 0 || view.Height <= 0 || tabs.Height <= 0 || tabs.Width <= 0) return false;
            return tabs.Contains(view) ||
                tabs.Left <= view.Left && tabs.Right >= view.Right &&
                    (tabs.Bottom == view.Top || tabs.Top == view.Bottom) ||
                tabs.Top <= view.Top && tabs.Bottom >= view.Bottom &&
                    (tabs.Right == view.Left || tabs.Left == view.Right);
        }

        internal static void Check(Func<uint, ulong> query)
        {
            ulong count = query(0x1304); // TCM_GETITEMCOUNT
            if (count >= 2 && count <= Int32.MaxValue && query(0x130B) < count) // TCM_GETCURSEL
                throw new Failure("input_unavailable",
                    "this editor can switch documents on one window and cannot address an individual page");
        }
    }

    // Scintilla's scalar editing commands use the document's real anchor,
    // caret, character boundaries, undo units and current word definition.
    // No document data is fetched or rewritten.
    internal static class ScintillaInput
    {
        internal static bool Matches(NativeCharacterClassEvidence evidence)
        {
            return String.Equals(evidence.NativeClass, "Scintilla", StringComparison.OrdinalIgnoreCase) &&
                   String.Equals(evidence.RealClass, "Scintilla", StringComparison.OrdinalIgnoreCase);
        }

        // Cold App input can ask the owning window to restore its receiver.
        // Do not prepare for a key that needs a different input mechanism.
        internal static ulong InactiveDocument(string key, Func<uint, ulong> query)
        {
            if (key == null)
            {
                if (query(2570) == 0 || query(2140) != 0) return 0;
            }
            else
            {
                var chord = EditorChord.From(NativeKeys.Chord(key));
                if (chord == null || Resolve(chord, message => (uint)query(message)) == null) return 0;
            }
            return query(2381) == 0 ? query(2357) : 0; // SCI_GETFOCUS, SCI_GETDOCPOINTER
        }

        internal static void RequireRestored(ulong original, Func<uint, ulong> query, KeyboardSession session)
        {
            if (original == 0 || query(2381) != 1)
                throw new Failure("input_unavailable", "the editor did not confirm local keyboard focus");
            session.Document.Observe(original);
            session.Document.Observe(query(2357));
        }

        static uint Command(EditorChord key)
        {
            if (!key.Control)
            {
                if (key.Code == 37) return key.Shift ? 2305u : 2304u; // SCI_CHARLEFT[EXTEND]
                if (key.Code == 39) return key.Shift ? 2307u : 2306u; // SCI_CHARRIGHT[EXTEND]
                return 0;
            }
            switch (key.Code)
            {
                case 37: return key.Shift ? 2309u : 2308u; // SCI_WORDLEFT[EXTEND]
                // Ctrl+Shift+Right can stop at the end of the word or the
                // beginning of the next one. Only a host-published binding
                // can disambiguate. Plain Ctrl+Right uses SCI_WORDRIGHT.
                case 39: return key.Shift ? 0u : 2310u;
                case 36: return key.Shift ? 2317u : 2316u; // SCI_DOCUMENTSTART[EXTEND]
                case 35: return key.Shift ? 2319u : 2318u; // SCI_DOCUMENTEND[EXTEND]
            }
            if (key.Shift) return 0;
            if (key.Code == 'A') return 2013; // SCI_SELECTALL
            if (key.Code == 'Z') return 2176; // SCI_UNDO
            if (key.Code == 'Y') return 2011; // SCI_REDO
            return 0;
        }

        internal static NativeWindowKey Resolve(EditorChord key, Func<uint, uint> query)
        {
            uint command = Command(key);
            if (command == 0) return null;
            // SCI_GETSELECTIONS / SCI_GETSELECTIONMODE. A class name alone
            // is not positive evidence of this editing protocol.
            if (query(2570) != 1 || query(2423) != 0) return null;
            if ((command == 2176 || command == 2011) &&
                (query(2140) != 0 || query(command == 2176 ? 2174u : 2016u) != 1))
                return null;
            return new NativeWindowKey { EditCommand = command, Mechanism = "Scintilla.Command" };
        }
    }
}
