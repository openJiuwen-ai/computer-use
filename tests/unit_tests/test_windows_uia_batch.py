# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise UIA batch reads with in-process COM substitutes and no desktop access."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

WINDOWS = Path(__file__).resolve().parents[2] / "os_adapter/windows"
FRAMEWORK = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319"
CSC = FRAMEWORK / "csc.exe"
INTEROP = WINDOWS / ".build/Interop.NativeUIA.dll"


@pytest.mark.skipif(not CSC.exists() or not INTEROP.exists(), reason="Build the .NET Framework driver first.")
def test_window_batch_preserves_raw_fields_live_fallback_and_probe_budget(tmp_path):
    interop = shutil.copy2(INTEROP, tmp_path)
    program = tmp_path / "Batch.cs"
    program.write_text(PROGRAM, encoding="utf-8")
    binary = tmp_path / "Batch.exe"
    libraries = (
        "System", "System.Core", "System.Web.Extensions", "System.Drawing", "System.Windows.Forms", "WPF/WindowsBase",
        "WPF/UIAutomationClient", "WPF/UIAutomationTypes", "WPF/UIAutomationProvider",
        "WPF/UIAutomationClientsideProviders",
    )
    args = [
        "/nologo", "/warnaserror+", "/platform:x64", "/main:ComputerUse.Windows.Batch", f"/out:{binary}",
        f"/reference:{interop}", *(f"/reference:{FRAMEWORK / name}.dll" for name in libraries),
        *sorted((WINDOWS / "Sources").rglob("*.cs")), program,
    ]
    response = tmp_path / "batch.rsp"
    response.write_text("".join(f'"{arg}"\n' for arg in args), encoding="utf-8-sig")
    subprocess.run([CSC, f"@{response}"], cwd=tmp_path, check=True, timeout=60)
    subprocess.run([binary], cwd=tmp_path, check=True, timeout=10)


PROGRAM = """
using System;
using System.Reflection;
using System.Runtime.Remoting.Messaging;
using System.Runtime.Remoting.Proxies;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    sealed class Proxy : RealProxy
    {
        readonly Func<IMethodCallMessage, object> read;
        Proxy(Type type, Func<IMethodCallMessage, object> read) : base(type) { this.read = read; }
        internal static T For<T>(Func<IMethodCallMessage, object> read) where T : class
        {
            return (T)new Proxy(typeof(T), read).GetTransparentProxy();
        }
        public override IMessage Invoke(IMessage message)
        {
            var call = (IMethodCallMessage)message;
            try { return new ReturnMessage(read(call), call.Args, call.ArgCount, call.LogicalCallContext, call); }
            catch (Exception error) { return new ReturnMessage(error, call); }
        }
    }

    static class Batch
    {
        static void Main()
        {
            CheckLeafBudget();
            UIA.IUIAutomationCacheRequest request = null;
            request = Proxy.For<UIA.IUIAutomationCacheRequest>(m => m.MethodName == "Clone" ? request : null);
            var client = Proxy.For<UIA.IUIAutomation>(m => {
                if (m.MethodName == "CreateCacheRequest") return request;
                if (m.MethodName == "CompareElements") return 1;
                return null;
            });
            typeof(UiaClient).GetField("client", BindingFlags.Static | BindingFlags.NonPublic).SetValue(null, client);
            foreach (var role in new[] { ControlType.Window, ControlType.Button })
                if (NativeReadCache.ControlTypeId(role.Id) != role.Id || NativeReadCache.ControlTypeId(role) != role.Id)
                    throw new Exception("Numeric and decoded UIA roles must agree.");
            foreach (var unknown in new object[] { null, AutomationElement.NotSupported, Int32.MaxValue })
                if (NativeReadCache.ControlTypeId(unknown) != 0)
                    throw new Exception("Missing and unknown roles require independent boundary evidence.");
            foreach (bool foreground in new[] { true, false })
            {
                Check(foreground, 51, 51, ControlType.Window.Id);
                Check(foreground, 0, 0, ControlType.Button.Id);
                Check(foreground, AutomationElement.NotSupported, 0, Int32.MaxValue);
            }
        }

        static void CheckLeafBudget()
        {
            var owner = new NativeRootProbe();
            var request = new Request(CancellationToken.None, 5000);
            var pending = new TaskCompletionSource<UiaElement>();
            using (var ready = new NativeRootProbe.Leaf(owner, Task.FromResult<UiaElement>(null),
                                                        request, request.Deadline))
                if (ready.Read() != null) throw new Exception("Expected a confirmed empty leaf.");
            if (owner.Blocked) throw new Exception("A completed probe must not retire its worker.");

            // Leave the provider pending. The observation boundary must not
            // be confused with a completed empty leaf or a request failure.
            double started = Wire.Now;
            try
            {
                using (var leaf = new NativeRootProbe.Leaf(owner, pending.Task, request, started + 20))
                    leaf.Read();
                throw new Exception("Missing observation timeout.");
            }
            catch (NativeFieldUnavailable error)
            {
                if (error.State != "timeout" || !owner.Blocked) throw;
            }
            if (Wire.Now - started >= 1000) throw new Exception("Ignored the shorter observation budget.");
            if (owner.FirstChild(null, request, request.Deadline) != null)
                throw new Exception("New work was queued behind a blocked provider.");

            foreach (bool cancel in new[] { true, false })
            {
                owner = new NativeRootProbe();
                using (var source = new CancellationTokenSource())
                {
                    started = Wire.Now;
                    var limited = new Request(source.Token, cancel ? 5000 : 30);
                    if (cancel) source.CancelAfter(30);
                    try
                    {
                        using (var leaf = new NativeRootProbe.Leaf(owner, pending.Task, limited, Wire.Now + 2000))
                            leaf.Read();
                        throw new Exception("Missing terminal request error.");
                    }
                    catch (Failure error)
                    {
                        if (error.Code != (cancel ? "cancelled" : "deadline_exceeded") || !owner.Blocked)
                            throw;
                    }
                    if (Wire.Now - started >= 1000) throw new Exception("Waited past cancellation or deadline.");
                }
            }

            // A field can fail before the child route even runs.
            owner = new NativeRootProbe();
            var original = new InvalidOperationException("field failed");
            started = Wire.Now;
            try
            {
                using (new NativeRootProbe.Leaf(owner, pending.Task, request, request.Deadline))
                    throw original;
            }
            catch (InvalidOperationException error)
            {
                if (error != original || !owner.Blocked) throw;
            }
            if (Wire.Now - started >= 1000) throw new Exception("Cleanup waited for an abandoned provider.");
        }

        static void Check(bool foreground, object raw, int handle, int role)
        {
            int cached = 0, live = 0, logged = 0;
            int id = AutomationElement.NativeWindowHandleProperty.Id;
            int name = AutomationElement.NameProperty.Id;
            UIA.IUIAutomationElement source = null;
            source = Proxy.For<UIA.IUIAutomationElement>(m => {
                if (m.MethodName == "BuildUpdatedCache") return source;
                if (m.MethodName == "GetCachedChildren") return null;
                if (m.MethodName == "GetRuntimeId") return new int[] { 7, 5 };
                if (m.MethodName == "GetCachedPropertyValueEx")
                {
                    int field = (int)m.Args[0];
                    if (field == AutomationElement.RuntimeIdProperty.Id) return new int[] { 7, 5 };
                    if (field == AutomationElement.ControlTypeProperty.Id) return role;
                    if (field == name) throw new InvalidOperationException("no cached name");
                    if (field == id) { cached++; return (int)m.Args[1] == 1 ? raw : handle; }
                }
                if (m.MethodName == "GetCurrentPropertyValueEx" && (int)m.Args[0] == name) return ++live;
                throw new Exception("Unexpected provider call " + m.MethodName);
            });
            var cache = new NativeReadCache(new[] { "Name", "NativeWindowHandle", "ControlType" }, () => {}, s => {},
                (key, field, error) => { if (field == name) logged++; }, foreground);
            var root = new UiaElement(source);
            cache.PrefetchSubtree(root);
            if (!cache.HasSubtree) throw new Exception(cache.PrefetchFailure);
            var element = cache.Snapshot(root);
            cache.Get(element, AutomationElement.ControlTypeProperty);
            if (cache.KnownNonWindow(element) != (foreground && role == ControlType.Button.Id))
                throw new Exception("A window or unknown control type cannot bypass host resolution: " + role);
            if (cache.RelationHandle(element) != new IntPtr(handle) || !Equals(cache.Get(element, id), raw))
                throw new Exception("Relation defaults must not replace a raw field.");
            if (cached != (foreground ? 1 : 2))
                throw new Exception("Unexpected HWND access count " + cached);
            if (!Equals(cache.Get(element, name), 1) || !Equals(cache.Get(element, name), 2) || logged != 2)
                throw new Exception("A failed cached read must report the error and resample live.");
        }
    }
}
"""
