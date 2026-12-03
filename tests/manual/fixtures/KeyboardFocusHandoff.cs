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

        static object Run()
        {
            var actual = new List<object>();
            int reads = 0, switchAt = 0, switches = 0;
            var store = new NativeReadStore(element => {
                if (++reads == switchAt) { Focus(neighbor); switches++; }
                return NativeReadStore.Runtime(element);
            });
            var provider = new NativeUiaKeyboard(store, allowGlobalInput: true);
            var keyboard = new NativeKeyboard(provider);
            Focus(original);
            var w = store.RetainWindow(handle, R(), false);
            string node = store.Keep(UiaElement.FocusedElement, w, R());
            var target = Wire.Obj("session", "test", "instance", w.Native.Selector, "rootWindow", w.Native.Ref,
                                  "surface", w.Native.Scope, "node", node, "capture", null);
            reads = 0;
            if (!provider.Read(target, new string[0], R()).Ready || reads == 0)
                throw new Exception("Could not establish the normal input route");
            int lastIdentity = reads;
            foreach (bool move in new[] {true, false})
            {
                Focus(original);
                var op = new NativeWriteOperation(target, Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "F8")));
                var offer = Wire.Object(keyboard.Inspect(op, target, new string[0], R()));
                var id = Wire.Object(Wire.Array(offer["primitives"])[0])["id"];
                var command = Wire.Obj("kind", "key_sequence", "primitiveId", id, "target", target, "foreground", false);
                int beforeOriginal = originalKeys, beforeNeighbor = neighborKeys;
                reads = 0;
                switchAt = move ? lastIdentity : 0;
                var reply = Wire.Object(keyboard.Execute(op, command, R()));
                switchAt = 0;
                // The application receives SendInput asynchronously.
                Thread.Sleep(250);
                actual.Add(new { route = "key", move, switches, dispatch = reply["dispatch"], error = reply["errorCode"],
                                 originalKeys = originalKeys - beforeOriginal, neighborKeys = neighborKeys - beforeNeighbor });
            }
            Focus(original);
            var sequence = provider.BeginSequence(provider.Read(target, new string[0], R(), true), R());
            reads = 0;
            sequence.Validate(R());
            int lastSequenceIdentity = reads;
            if (lastSequenceIdentity == 0)
                throw new Exception("The pinned sequence did not validate its original object identity");
            foreach (bool move in new[] {true, false})
            {
                Focus(original);
                int beforeSwitches = switches;
                reads = 0;
                switchAt = move ? lastSequenceIdentity : 0;
                var before = window.Dispatcher.Invoke(() => new[] { original.Text, neighbor.Text });
                var textOp = new NativeWriteOperation(target, Wire.Obj("kind", "insert", "parameters", Wire.Obj("text", "X")));
                var result = Wire.Obj("dispatch", "notDispatched");
                var request = R();
                string failure = null;
                // The same pinned sequence guards paste and composite typing. A single
                // Unicode scalar lets the controls report delivery without touching the clipboard.
                try { keyboard.SendBatch(textOp, NativeText.Characters("X").Single(), request, result, () => sequence.Validate(request)); }
                catch (Failure error) { failure = error.Code; }
                Thread.Sleep(250);
                var after = window.Dispatcher.Invoke(() => new[] { original.Text, neighbor.Text });
                switchAt = 0;
                bool moved = switches != beforeSwitches;
                actual.Add(new { route = "pinnedSequence", move, moved, error = failure, dispatch = result["dispatch"],
                                 originalAdded = after[0].Length - before[0].Length,
                                 neighborAdded = after[1].Length - before[1].Length, before, after });
            }
            return actual;
        }

        [STAThread]
        static int Main(string[] args)
        {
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
                        var evidence = Run();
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
