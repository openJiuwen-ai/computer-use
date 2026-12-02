// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

namespace ComputerUse.Windows
{
    // PURE mechanism evidence for selection editing, independent of WM_CHAR
    // eligibility. It does not assert absence of application message handlers.
    internal sealed class NativeSelectionInsertMechanism
    {
        internal readonly string NativeClass, RealClass;
        NativeSelectionInsertMechanism(NativeCharacterClassEvidence evidence)
        {
            NativeClass = evidence.NativeClass;
            RealClass = evidence.RealClass;
        }

        internal static NativeSelectionInsertMechanism Resolve(NativeCharacterClassEvidence evidence, long style,
                                                               bool multiline)
        {
            const long multilineStyle = 4;
            const long formattedOrReadOnly = 8 | 16 | 32 | 0x400 | 0x800 | 0x2000;
            if (!evidence.Unicode || !evidence.Edit || (style & formattedOrReadOnly) != 0 ||
                ((style & multilineStyle) != 0) != multiline)
                return null;
            // A wrapped single-line edit may validate individual characters (e.g. an input mask).
            // Its Edit base class alone does not authorize bypassing those handlers with EM_REPLACESEL.
            if (!multiline && (!evidence.SystemEdit || !System.String.Equals(evidence.NativeClass, "Edit",
                    System.StringComparison.OrdinalIgnoreCase)))
                return null;
            return new NativeSelectionInsertMechanism(evidence);
        }

        internal bool Same(NativeSelectionInsertMechanism current)
        {
            return current != null && NativeClass == current.NativeClass && RealClass == current.RealClass;
        }
    }
}
