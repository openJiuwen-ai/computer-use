// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // The capture worker shares only Wire.cs and has no input authority.
    internal sealed partial class Request
    {
        internal readonly NativeSystemInput SystemInput = new NativeSystemInput();
    }

    // Per public request, bounded by the three phases, independent of text
    // length. An entered batch may not have returned. A rejected batch has
    // returned and can still have an accepted prefix.
    internal sealed class NativeSystemInput
    {
        sealed class Counts
        {
            internal int Entered, Returned, Offered, Accepted;
            internal bool Uncertain;
            internal int? Error;
        }

        [ThreadStatic] internal static int? LastError;
        readonly Dictionary<string, Counts> phases = new Dictionary<string, Counts>();

        internal int Send(string stage, int offered, Func<int> submit)
        {
            Counts counts;
            if (!phases.TryGetValue(stage, out counts)) phases.Add(stage, counts = new Counts());
            counts.Entered++;
            counts.Offered += offered;
            LastError = null;
            int accepted;
            try { accepted = submit(); }
            catch { counts.Uncertain = true; throw; }
            counts.Returned++;
            if (accepted >= 0 && accepted <= offered) counts.Accepted += accepted;
            else counts.Uncertain = true;
            if (accepted != offered && LastError.HasValue) counts.Error = LastError;
            return accepted;
        }

        internal void Include(Dictionary<string, object> receipt)
        {
            if (phases.Count == 0) return;
            if (!receipt.ContainsKey("impact") || receipt["impact"] == null)
                receipt["impact"] = Wire.Obj("coverage", "partial", "effects", new object[0],
                    "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
            var batches = new List<object>();
            foreach (var name in new[] { "preparation", "input", "cleanup" })
            {
                Counts counts;
                if (!phases.TryGetValue(name, out counts)) continue;
                batches.Add(Wire.Obj("stage", name, "entered", counts.Entered, "returned", counts.Returned,
                    "offered", counts.Offered, "accepted", counts.Accepted, "uncertain", counts.Uncertain,
                    "lastError", counts.Error));
            }
            Wire.Object(receipt["impact"])["systemInput"] = batches.ToArray();
        }
    }
}
