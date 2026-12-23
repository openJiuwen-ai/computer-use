// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;
using System.Runtime.InteropServices;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    // An asynchronous accessibility provider can return its last resolved
    // enclosing object while it is still resolving a more precise hit.
    // After a silent edit, look for two fresh refinements at the editor.
    // These observations never choose a receiver, move focus or send input.
    internal sealed class NativeDocumentRefresh
    {
        readonly UIA.IAccessible client;
        readonly UiaElement document, editor;
        readonly int role;
        Rectangle field, enclosing;
        bool observed;
        int next, completed;
        double requested;

        internal NativeDocumentRefresh(UIA.IAccessible client, UiaElement document, UiaElement editor, int role)
        {
            this.client = client;
            this.document = document;
            this.editor = editor;
            this.role = role;
        }

        static Rectangle Bounds(UiaElement element)
        {
            var b = element.Native.CurrentBoundingRectangle;
            return Rectangle.FromLTRB(b.left, b.top, b.right, b.bottom);
        }

        Rectangle Location(object answer, bool exact)
        {
            // CHILDID_SELF is a valid hit. VT_EMPTY and unresolvable child
            // ids are not evidence of a container or a completed query.
            var hit = Equals(answer, 0) ? client : answer as UIA.IAccessible;
            if (hit == null || exact && !Equals(hit.get_accRole(0), role)) return Rectangle.Empty;
            int x, y, width, height;
            hit.accLocation(out x, out y, out width, out height, 0);
            return new Rectangle(x, y, width, height);
        }

        void RequestContainer()
        {
            // Stay inside the same accessible document. A full-size or
            // clipped editor may provide no independent region to query.
            var area = Bounds(document);
            int x = field.Left + field.Width / 2, y = field.Top + field.Height / 2;
            switch (next++ % 5)
            {
                case 0: x = field.Left - 1; break;
                case 1: y = field.Top - 1; break;
                case 2: x = field.Right; break;
                case 3: y = field.Bottom; break;
                default: x = area.Left + 1; y = area.Top + 1; break;
            }
            if (!area.Contains(x, y) || field.Contains(x, y)) return;
            var candidate = Location(client.accHitTest(x, y), false);
            if (!candidate.Contains(field) || !candidate.Contains(x, y)) return;
            enclosing = candidate;
            requested = Wire.Now;
        }

        internal bool Advanced(object center)
        {
            try
            {
                var current = Bounds(editor);
                if (current != field)
                {
                    field = current;
                    enclosing = Rectangle.Empty;
                    observed = false;
                    completed = 0;
                }
                if (field.Width <= 0 || field.Height <= 0) return false;
                if (!enclosing.IsEmpty && Location(center, false) == enclosing)
                {
                    observed = true;
                    return false;
                }
                if (Location(center, true) != field) return false;
                // A single exact hit may be an old local approximation.
                // Only the enclosing hit followed by this editor counts.
                if (observed)
                {
                    if (++completed == 2) return true;
                    observed = false;
                }
                else if (!enclosing.IsEmpty && Wire.Now < requested + 75) return false;
                enclosing = Rectangle.Empty;
                RequestContainer();
            }
            catch (COMException) { /* Other progress evidence may still arrive. */ }
            return false;
        }
    }
}
