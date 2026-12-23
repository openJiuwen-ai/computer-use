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
        static NativeDragProxy heldDrag;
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
            var objects = new NativeUiaObjects(reader.Store, heldDrag.Pair);
            var pointerProvider = new NativeWindowsPointer(reader.Store, captures, globalInputAllowed, heldDrag.Pair, objects);
            var pointer = new NativePointer(pointerProvider);
            var clipboard = new NativeWindowsClipboard(heldDrag.Pair);
            var keyboard = new NativeKeyboard(new NativeUiaKeyboard(reader.Store, pair: heldDrag.Pair), clipboard);
            var desktopKeyboard = new NativeKeyboard(new NativeDesktopKeyboard(globalInputAllowed), clipboard);
            var execution = new NativeExecution(objects, keyboard, pointer,
                                                new NativeScroll(new NativeUiaScroll(reader.Store)), desktopKeyboard,
                                                new NativeUiaCurrentReceiver(reader.Store), heldDrag,
                                                new NativeAppDragEndpoints(reader.Store, pointerProvider));
            return new NativeRuntime(session, reader, execution, new NativeCapture(reader.Store, session, captures),
                                     AgentPointerFeedback.Point, new NativeApplicationLaunch(session, reader.Store), heldDrag,
                                     target => NativeDesktopEvents.ObserveOwner(reader.Store.RetainedHandle(target)),
                                     reader.NoteVisualInput);
        }

        [MTAThread]
        static int Main(string[] args)
        {
            Console.InputEncoding = new UTF8Encoding(false);
            Console.OutputEncoding = new UTF8Encoding(false);
            if (args.Length == 1 && args[0] == "--window-directory-worker")
                return NativeWindowDiscovery.RunWorker();
            if (args.Length == 1 && args[0] == "--application-name-worker")
                return NativeApplicationNames.RunWorker();
            if (args.Length == 1 && args[0] == "--mcp-activity-banner")
                return McpActivityBanner.Run();
            try
            {
                bool owner = args.Length == 2 && args[0] == "--directed-input-owner";
                bool guard = args.Length == 1 && args[0] == "--directed-input-guard";
                DirectedInputGuard.ReadEndpoint();
                // The stable driver needs its own passive capture-end evidence
                // to recover a held pair after the input owner exits.
                bool worker = args.Contains("--native-worker");
                bool permissions = args.Contains("--check-permissions") || args.Contains("--request-permissions");
                Native.Initialize(worker, !worker && !permissions);
                if (guard) return DirectedInputGuard.Run();
                if (owner)
                    return new DirectedInputHost().Run(Int32.Parse(args[1]));
                if (permissions)
                {
                    Console.WriteLine(Wire.Json(NativeInputAccess.Permissions()));
                    return 0;
                }

                if (worker)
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
                    var driver = new Driver(CreateRuntime, Wire.Str(bootstrap, "session"), () => workerStore == null ? new object[0] : workerStore.WindowCheckpoint(), () => workerReader != null && workerReader.NeedsRestart, () => AgentPointerFeedback.Latest,
                                            captureCheckpoint: id => workerCaptures.Checkpoint(id));
                    AgentPointerFeedback.Output = driver.Display;
                    try
                    {
                        driver.Run();
                    }
                    finally
                    {
                        AgentPointerFeedback.Output = null;
                    }
                }
                else
                {
                    NativeIsolatedRuntime runtime = null;
                    new Driver((session, globalInputAllowed) => runtime = new NativeIsolatedRuntime(session, globalInputAllowed), stopDisplay: () =>
                    {
                        if (runtime != null)
                            runtime.StopDisplay();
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
