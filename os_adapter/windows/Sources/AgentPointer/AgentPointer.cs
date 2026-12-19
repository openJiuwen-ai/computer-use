// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // Only this background subscriber owns the control-free display stream.
    internal static class AgentPointer
    {
        internal static NativeMailbox<NativeActivity> Connect(string session)
        {
            return AgentPointerReader.Start<NativeActivity>(items => Reduce(session, items));
        }

        // Only compact, anonymous frames can back up behind a stalled stdin pipe.
        static void Reduce(string session, IEnumerable<NativeActivity> items)
        {
            var scene = new AgentPointerProjection();
            using (var frames = AgentPointerReader.Start<AgentPointerFrame>(queue => Forward(session, queue)))
                foreach (var item in items)
                {
                    AgentPointerFrame frame;
                    try { frame = scene.Project(item); }
                    catch (System.Exception) { continue; }
                    if (frame != null && frames != null) frames.Post(frame);
                }
        }

        static void Forward(string session, IEnumerable<AgentPointerFrame> frames)
        {
            // A separate kill-on-close job also contains a suspended renderer
            // when the driver exits. All child I/O and disposal stay on this thread.
            using (var stream = frames.GetEnumerator())
            {
                while (stream.MoveNext())
                {
                    if (stream.Current.Kind == "cancel" || stream.Current.Kind == "end") continue;
                    using (var child = new NativeChildProcess("--agent-pointer " + AgentPointerFrame.Tag(session)))
                    {
                        long handle = AgentPointerHost.Start(child.ProcessId);
                        if (handle == 0) return;
                        child.Send(handle);
                        do { child.Send(stream.Current); } while (stream.MoveNext());
                    }
                    return;
                }
            }
        }
    }
}
