// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal static class NativeStartMenu
    {
        [ComImport, Guid("2246EA2D-CAEA-4444-A3C4-6DE827E44313"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IAppVisibility
        {
            [PreserveSig] int GetAppVisibilityOnMonitor(IntPtr monitor, out int visibility);
            [PreserveSig] int IsLauncherVisible([MarshalAs(UnmanagedType.Bool)] out bool visible);
        }

#if NET5_0_OR_GREATER
        [System.Runtime.Versioning.SupportedOSPlatform("windows")]
#endif
        internal static bool? Visible()
        {
            object instance = null;
            try
            {
                var type = Type.GetTypeFromCLSID(new Guid("7E5FE3D9-985F-4908-91F9-EE19F9FD1514"), true);
                instance = Activator.CreateInstance(type);
                bool visible;
                return ((IAppVisibility)instance).IsLauncherVisible(out visible) == 0 ? (bool?)visible : null;
            }
            catch (COMException) { return null; }
            catch (InvalidCastException) { return null; }
            finally { if (instance != null) Marshal.ReleaseComObject(instance); }
        }

        internal static bool OwnsNewPopup(IntPtr shell, IntPtr foreground, IntPtr rootOwner, IntPtr lastPopup,
                                         bool? launcherVisible)
        {
            return launcherVisible == true && shell != IntPtr.Zero && foreground != IntPtr.Zero &&
                   foreground != shell && rootOwner == shell && lastPopup == foreground;
        }
    }
}
