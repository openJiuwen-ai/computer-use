// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Globalization;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal static class TextBoundary
    {
        // Offsets refer to the original UTF-16 payload, never to a normalized
        // copy. A null map means every scalar starts a new text element.
        internal static bool[] Starts(string text)
        {
            for (int i = 0; i < text.Length; i++)
            {
                if (text[i] < 128 && text[i] != '\r') continue;
                var starts = new bool[text.Length];
                // Framework 4.x predates extended grapheme support in
                // StringInfo. Use the system ICU on supported Windows builds.
                if (Environment.Version.Major < 5 && Environment.OSVersion.Platform == PlatformID.Win32NT)
                {
                    if (TrySystemBreaks(text, starts)) return starts;
                    Array.Clear(starts, 0, starts.Length);
                }
                foreach (int offset in StringInfo.ParseCombiningCharacters(text))
                    starts[offset] = true;
                for (int j = 1; j < text.Length; j++)
                    if (text[j] == '\n' && text[j - 1] == '\r') starts[j] = false;
                return starts;
            }
            return null;
        }

        [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
        [DllImport("icu.dll", ExactSpelling = true, CallingConvention = CallingConvention.Cdecl)]
        static extern IntPtr ubrk_open(int kind, IntPtr locale, IntPtr text, int length, ref int error);
        [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
        [DllImport("icu.dll", ExactSpelling = true, CallingConvention = CallingConvention.Cdecl)]
        static extern int ubrk_next(IntPtr iterator);
        [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
        [DllImport("icu.dll", ExactSpelling = true, CallingConvention = CallingConvention.Cdecl)]
        static extern void ubrk_close(IntPtr iterator);

        static bool TrySystemBreaks(string text, bool[] starts)
        {
            // ICU keeps the original buffer until the iterator is closed.
            // Release both before invoking any application code.
            var pin = GCHandle.Alloc(text, GCHandleType.Pinned);
            try
            {
                int error = 0;
                var iterator = ubrk_open(0, IntPtr.Zero, pin.AddrOfPinnedObject(), text.Length, ref error); // UBRK_CHARACTER
                if (iterator == IntPtr.Zero) return false;
                try
                {
                    if (error > 0) return false; // zero and warnings are success
                    int offset = 0;
                    while (offset < text.Length)
                    {
                        starts[offset] = true;
                        int next = ubrk_next(iterator);
                        if (next <= offset || next > text.Length) return false;
                        offset = next;
                    }
                    return true;
                }
                finally { ubrk_close(iterator); }
            }
            catch (DllNotFoundException) { return false; }
            catch (EntryPointNotFoundException) { return false; }
            finally { pin.Free(); }
        }
    }
}
