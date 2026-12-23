// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;

namespace ComputerUse.Windows
{
    // Compile with the Windows driver sources. Only the identity-query port schedules the
    // handoff; window identity, UIA focused elements, GUI-thread focus and keyboard input are real.
    internal static class KeyboardFocusHandoff
    {
        static TextBox original, neighbor;
        static System.Windows.Window window;
        static IntPtr handle;
        static int originalKeys, neighborKeys;
        static Request R() { return new Request(CancellationToken.None, 10000); }

        static void Focus(TextBox field)
        {
            window.Dispatcher.Invoke(new Action(() => {
                if (Native.GetForegroundWindow() != handle || !field.Focus() || !field.IsKeyboardFocused)
                    throw new Exception("Fixture does not own the input focus");
            }));
        }

        static object Run(DirectedInputChannel pairs)
        {
            var actual = new List<object>();
            int reads = 0, switchAt = 0, switches = 0;
            var store = new NativeReadStore(element => {
                if (++reads == switchAt) { Focus(neighbor); switches++; }
                return NativeReadStore.Runtime(element);
            });
            Focus(original);
            var w = store.RetainWindow(handle, R(), false);
            // This fixture is its own reader. Check its single retained
            // surface before forwarding a reservation to the real owner.
            var provider = new NativeUiaKeyboard(store, pair: (parameters, request) => {
                var command = Wire.Object(parameters["command"]);
                if (Wire.Str(command, "op") == "reserve")
                {
                    w.Native.Validate();
                    var root = Wire.Object(command["root"]);
                    if (Wire.Str(parameters, "surface") != w.Native.Scope ||
                        Wire.Str(root, "handle") != handle.ToInt64().ToString() ||
                        Convert.ToUInt32(root["pid"]) != w.Native.Pid ||
                        Wire.Str(root, "started") != w.Native.Started.ToString())
                        throw new Exception("Unexpected handoff window");
                    parameters.Remove("surface");
                }
                return pairs.Call(parameters, request);
            });
            var keyboard = new NativeKeyboard(provider);
            string node = store.Keep(UiaElement.FocusedElement, w, R());
            var target = Wire.Obj("session", "test", "instance", w.Native.Selector, "rootWindow", w.Native.Ref,
                                  "surface", w.Native.Scope, "node", node, "capture", null);
            reads = 0;
            if (!provider.Read(target, new string[0], R()).Ready || reads == 0)
                throw new Exception("Could not establish the normal input route");
            foreach (bool move in new[] {true, false})
            {
                Focus(original);
                var op = new NativeWriteOperation(target, Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "F8")));
                var offer = Wire.Object(keyboard.Inspect(op, target, new string[0], R()));
                var id = Wire.Object(Wire.Array(offer["primitives"])[0])["id"];
                var command = Wire.Obj("kind", "key_sequence", "primitiveId", id, "target", target, "foreground", false);
                int beforeOriginal = originalKeys, beforeNeighbor = neighborKeys;
                reads = 0;
                op.Contracts[(string)id].WindowKeyboard.Validate(R());
                int lastIdentity = reads;
                if (lastIdentity == 0) throw new Exception("No original identity check before key dispatch");
                reads = 0;
                switchAt = move ? lastIdentity : 0;
                var reply = Wire.Object(keyboard.Execute(op, command, R()));
                switchAt = 0;
                // Posted key messages are consumed asynchronously.
                Thread.Sleep(250);
                actual.Add(new { route = "key", move, switches, dispatch = reply["dispatch"], error = reply["errorCode"],
                                 detail = reply.ContainsKey("detail") ? reply["detail"] : null,
                                 originalKeys = originalKeys - beforeOriginal, neighborKeys = neighborKeys - beforeNeighbor });
            }
            Focus(original);
            foreach (bool move in new[] {true, false})
            {
                Focus(original);
                int beforeSwitches = switches;
                var before = window.Dispatcher.Invoke(() => new[] { original.Text, neighbor.Text });
                var textOp = new NativeWriteOperation(target, Wire.Obj("kind", "insert", "parameters", Wire.Obj("text", "X")));
                var offer = Wire.Object(keyboard.Inspect(textOp, target, new string[0], R()));
                var primitive = Wire.Object(Wire.Array(offer["primitives"])[0]);
                var command = Wire.Obj("kind", primitive["unit"], "primitiveId", primitive["id"], "target", target, "foreground", false);
                reads = 0;
                textOp.Contracts[(string)primitive["id"]].WindowKeyboard.Validate(R());
                if (reads == 0) throw new Exception("No original identity check before text dispatch");
                switchAt = move ? reads : 0;
                reads = 0;
                var result = Wire.Object(keyboard.Execute(textOp, command, R()));
                Thread.Sleep(250);
                var after = window.Dispatcher.Invoke(() => new[] { original.Text, neighbor.Text });
                switchAt = 0;
                bool moved = switches != beforeSwitches;
                actual.Add(new { route = "directedText", move, moved, error = result["errorCode"], dispatch = result["dispatch"],
                                 originalAdded = after[0].Length - before[0].Length,
                                 neighborAdded = after[1].Length - before[1].Length, before, after });
            }
            return actual;
        }

        [STAThread]
        static int Main(string[] args)
        {
            // The paired owner authenticates the executable as well as the
            // process. Run the same owner entry point from this test binary.
            if (args.Length == 2 && args[0] == "--directed-input-owner")
            {
                try
                {
                    Console.InputEncoding = new System.Text.UTF8Encoding(false);
                    Console.OutputEncoding = new System.Text.UTF8Encoding(false);
                    Native.Initialize(false, true);
                    return new DirectedInputHost().Run(Int32.Parse(args[1]));
                }
                catch (Exception error)
                {
                    Console.Error.WriteLine(error);
                    return 2;
                }
            }
            Native.Initialize();
            string output = args[0];
            var app = new Application();
            original = new TextBox {Text = "A"};
            neighbor = new TextBox {Text = "B"};
            original.PreviewKeyDown += (s,e) => { if (e.Key == Key.F8) Interlocked.Increment(ref originalKeys); };
            neighbor.PreviewKeyDown += (s,e) => { if (e.Key == Key.F8) Interlocked.Increment(ref neighborKeys); };
            var panel = new StackPanel();
            panel.Children.Add(original);
            panel.Children.Add(neighbor);
            window = new System.Windows.Window {Title = "CUA keyboard handoff " + Guid.NewGuid().ToString("N"),
                Width = 450, Height = 120, Content = panel };
            window.ContentRendered += delegate {
                handle = new WindowInteropHelper(window).Handle;
                window.Activate();
                var test = new Thread(() => {
                    try {
                        if (Native.GetForegroundWindow() != handle)
                            Native.Foreground(new NativeReadStore().RetainWindow(handle, R(), false).Native, true, R(), true);
                        object evidence;
                        using (var pairs = new DirectedInputChannel()) evidence = Run(pairs);
                        File.WriteAllText(output, Wire.Json(Wire.Obj("sharedHWND", handle.ToInt64(), "cases", evidence)));
                    } catch (Exception error) {
                        File.WriteAllText(output, Wire.Json(Wire.Obj("error", error.ToString())));
                    } finally { window.Dispatcher.BeginInvoke(new Action(app.Shutdown)); }
                });
                test.SetApartmentState(ApartmentState.MTA);
                test.Start();
            };
            app.Run(window);
            return 0;
        }
    }
}
