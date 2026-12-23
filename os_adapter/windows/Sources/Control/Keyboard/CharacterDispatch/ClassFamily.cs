// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    internal sealed class NativeCharacterClassEvidence
    {
        internal string NativeClass, RealClass;
        internal uint StandardClassIndex;
        internal bool Unicode;
        internal bool SystemEdit
        {
            get { return String.Equals(RealClass, "Edit", StringComparison.OrdinalIgnoreCase); }
        }
        internal bool Edit
        {
            get { return StandardClassIndex == 65536 + 4 || StandardClassIndex == 0 && SystemEdit; }
        }
        internal bool DocumentCommands { get { return ScintillaInput.Matches(this); } }
        internal bool PreferPasteMessage(bool shared)
        {
            // A host shortcut can be consumed before the embedded editor sees
            // it. Its edit protocol is independent of a typing session. Paste
            // has its own clipboard owner and no such session.
            return !shared && (Edit || RichEdit20 || DocumentCommands);
        }
        internal bool RichEdit20
        {
            get {
                // OLEACC class index 30 identifies the Unicode RichEdit 2.0 family.
                // The native message IDs for paragraph queries apply to this family.
                return StandardClassIndex == 65536 + 30 || StandardClassIndex == 0 &&
                       (String.Equals(RealClass, "RichEdit20W", StringComparison.OrdinalIgnoreCase) ||
                        String.Equals(RealClass, "RICHEDIT50W", StringComparison.OrdinalIgnoreCase) ||
                        String.Equals(RealClass, "RichEditD2DPT", StringComparison.OrdinalIgnoreCase) ||
                        String.Equals(RealClass, "RichEditD2D", StringComparison.OrdinalIgnoreCase));
            }
        }
    }
    internal sealed class NativeCharacterClassFamily
    {
        internal readonly string NativeClass, RealClass;
        internal NativeCharacterClassFamily(NativeCharacterClassEvidence evidence)
        {
            NativeClass = evidence.NativeClass;
            RealClass = evidence.RealClass;
        }
    }
    internal sealed class NativeCharacterClassResolution
    {
        internal NativeCharacterClassFamily Family;
        internal string Reason;
        internal Exception Error;
    }
    internal static class NativeCharacterClasses
    {
        internal static NativeCharacterClassResolution Resolve(NativeCharacterClassEvidence evidence)
        {
            if (evidence != null && evidence.Unicode && evidence.Edit &&
                !String.IsNullOrEmpty(evidence.NativeClass) && !String.IsNullOrEmpty(evidence.RealClass))
                return new NativeCharacterClassResolution {
                    Family = new NativeCharacterClassFamily(evidence), Reason = "confirmed Unicode Edit message class"
                };
            return new NativeCharacterClassResolution { Reason = "the HWND does not declare the Unicode Edit message class" };
        }
        // One optional initial query, no retry. The adapter preserves explicit
        // object-unavailable errors; caller cancellation/deadline propagate here.
        internal static NativeCharacterClassResolution Read(Func<NativeCharacterClassEvidence> query, Request request)
        {
            try
            {
                request.Check();
                var evidence = query();
                request.Check();
                return Resolve(evidence);
            }
            catch (Exception error)
            {
                request.Check();
                return new NativeCharacterClassResolution { Error = error,
                                                            Reason = "initial Edit class query failed: " +
                                                                     error.GetType().Name + ": " + error.Message };
            }
        }
        internal static void RequireCurrent(NativeCharacterClassFamily original, NativeCharacterClassEvidence current)
        {
            RequireNative(original, current);
            if (!current.Edit)
                throw new Failure("input_unavailable", "the original HWND no longer declares the Edit message class");
        }
        internal static void RequireNative(NativeCharacterClassFamily original, NativeCharacterClassEvidence current)
        {
            if (original == null || current == null || !current.Unicode ||
                original.NativeClass != current.NativeClass || original.RealClass != current.RealClass)
                throw new Failure("input_unavailable",
                                  "the original character HWND class changed; no alternate route used");
        }
    }
}
