// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Linq;
using System.Text;

namespace ComputerUse.Windows
{
    // Platform composition is separate from the protocol/session dispatcher.
    internal static class Program
    {
        static NativeReadStore workerStore;
        static NativeReadBackend workerReader;
        static NativePointerCaptures workerCaptures;
        static INativeHeldDrag heldDrag;
        static NativeMailbox<NativeActivity> workerActivity;
        static object[] checkpoint = new object[0];
        static object[] capturesCheckpoint = new object[0];
        static NativeRuntime CreateRuntime(string session, bool globalInputAllowed)
        {
            var reader = new NativeReadBackend(session);
            workerReader = reader;
            reader.Store.RestoreWindows(checkpoint);
            workerStore = reader.Store;
            var captures = new NativePointerCaptures();
            foreach (object raw in capturesCheckpoint)
                captures.Retain(NativePointerCapture.Restore(raw, session));
            workerCaptures = captures;
            var pointerProvider = new NativeWindowsPointer(reader.Store, captures, globalInputAllowed);
            var pointer = new NativePointer(pointerProvider);
            var clipboard = new NativeWindowsClipboard();
            var keyboard = new NativeKeyboard(new NativeUiaKeyboard(reader.Store, pointer, allowGlobalInput: globalInputAllowed), clipboard);
            var desktopKeyboard = new NativeKeyboard(new NativeDesktopKeyboard(globalInputAllowed), clipboard);
            var execution = new NativeExecution(new NativeUiaObjects(reader.Store), keyboard, pointer,
                                                new NativeScroll(new NativeUiaScroll(reader.Store)), desktopKeyboard,
                                                new NativeUiaCurrentReceiver(reader.Store), heldDrag,
                                                new NativeAppDragEndpoints(reader.Store, pointerProvider));
            return new NativeRuntime(session, reader, execution, new NativeCapture(reader.Store, session, captures),
                                     workerActivity, new NativeApplicationLaunch(session, reader.Store), heldDrag);
        }

        [MTAThread]
        static int Main(string[] args)
        {
            Console.InputEncoding = new UTF8Encoding(false);
            Console.OutputEncoding = new UTF8Encoding(false);
            if (args.Length == 2 && args[0] == "--agent-pointer")
                return AgentPointerDisplay.Run(args[1]);
            if (args.Length == 1 && args[0] == "--window-directory-worker")
                return NativeWindowDiscovery.RunWorker();
            if (args.Length == 1 && args[0] == "--application-name-worker")
                return NativeApplicationNames.RunWorker();
            try
            {
                if (args.Length == 1 && args[0] == "--mcp-activity-banner")
                    return McpActivityBanner.Run();
                Native.Initialize();
                if (args.Contains("--check-permissions") || args.Contains("--request-permissions"))
                {
                    Console.WriteLine(Wire.Json(NativeInputAccess.Permissions()));
                    return 0;
                }

                if (args.Contains("--native-worker"))
                {
                    string line = Console.ReadLine();
                    if (line == null)
                        return 0;
                    var bootstrap = Wire.Object(Wire.Serializer().DeserializeObject(line));
                    heldDrag = new NativeDragProxy(Wire.Str(bootstrap, "heldPipe"), Wire.Str(bootstrap, "session"));
                    checkpoint = Wire.Array(bootstrap["windows"]);
                    capturesCheckpoint = Wire.Array(bootstrap["captures"]);
                    Console.WriteLine(Wire.Json(Wire.Obj("ready", true)));
                    Console.Out.Flush();
                    string session = Wire.Str(bootstrap, "session");
                    using (workerActivity = AgentPointerFeedback.Connect(session))
                        new Driver(CreateRuntime, session, () => workerStore == null ? new object[0] : workerStore.WindowCheckpoint(),
                            () => workerReader != null && workerReader.NeedsRestart,
                            captureCheckpoint: id => workerCaptures.Checkpoint(id)).Run();
                }
                else
                {
                    string session = Guid.NewGuid().ToString();
                    NativeIsolatedRuntime runtime = null;
                    using (var activity = AgentPointer.Connect(session))
                        new Driver((id, allowed) => runtime = new NativeIsolatedRuntime(id, allowed, activity: activity),
                            session, onDisconnect: () =>
                            {
                                if (runtime != null) runtime.OnDisconnect();
                            }).Run();
                }

                return 0;
            }
            catch (Exception e)
            {
                Console.Error.WriteLine(e);
                return 1;
            }
        }
    }
}
