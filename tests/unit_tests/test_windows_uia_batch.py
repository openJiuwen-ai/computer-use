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
def test_window_handle_preserves_raw_field_and_live_fallback(tmp_path):
    interop = shutil.copy2(INTEROP, tmp_path)
    program = tmp_path / "Batch.cs"
    program.write_text(PROGRAM, encoding="utf-8")
    binary = tmp_path / "Batch.exe"
    libraries = (
        "System", "System.Core", "System.Web.Extensions", "System.Drawing", "System.Windows.Forms", "WPF/WindowsBase",
        "WPF/UIAutomationClient", "WPF/UIAutomationTypes", "WPF/UIAutomationProvider", "WPF/UIAutomationClientsideProviders",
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
            UIA.IUIAutomationCacheRequest request = null;
            request = Proxy.For<UIA.IUIAutomationCacheRequest>(m => m.MethodName == "Clone" ? request : null);
            var client = Proxy.For<UIA.IUIAutomation>(m => {
                if (m.MethodName == "CreateCacheRequest") return request;
                if (m.MethodName == "CompareElements") return 1;
                return null;
            });
            typeof(UiaClient).GetField("client", BindingFlags.Static | BindingFlags.NonPublic).SetValue(null, client);
            foreach (bool foreground in new[] { true, false })
            {
                Check(foreground, 51, 51);
                Check(foreground, 0, 0);
                Check(foreground, AutomationElement.NotSupported, 0);
            }
        }

        static void Check(bool foreground, object raw, int handle)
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
                    if (field == name) throw new InvalidOperationException("no cached name");
                    if (field == id) { cached++; return (int)m.Args[1] == 1 ? raw : handle; }
                }
                if (m.MethodName == "GetCurrentPropertyValueEx" && (int)m.Args[0] == name) return ++live;
                throw new Exception("Unexpected provider call " + m.MethodName);
            });
            var cache = new NativeReadCache(new[] { "Name", "NativeWindowHandle" }, () => {}, s => {},
                (key, field, error) => { if (field == name) logged++; }, foreground);
            var root = new UiaElement(source);
            cache.PrefetchSubtree(root);
            if (!cache.HasSubtree) throw new Exception(cache.PrefetchFailure);
            var element = cache.Snapshot(root);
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
