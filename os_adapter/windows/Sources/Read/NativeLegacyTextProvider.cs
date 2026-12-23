// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Linq;
using System.Windows.Automation;
using System.Windows.Automation.Provider;

namespace ComputerUse.Windows
{
    // AutomationElement.FromHandle installs managed proxies for the entire
    // process. Even native COM queries then see a background USER menu as
    // an empty Pane. Ask the framework's matching provider directly, for
    // text only. No global proxy registration and no second element tree.
    internal static class NativeLegacyTextProvider
    {
        static bool Matches(ClientSideProviderDescription description, string name, bool baseClass)
        {
            if (String.IsNullOrEmpty(name) || String.IsNullOrEmpty(description.ClassName) ||
                !String.IsNullOrEmpty(description.ImageName)) return false;
            if (baseClass && (description.Flags & ClientSideProviderMatchIndicator.DisallowBaseClassNameMatch) != 0)
                return false;
            return (description.Flags & ClientSideProviderMatchIndicator.AllowSubstringMatch) != 0
                ? name.IndexOf(description.ClassName, StringComparison.OrdinalIgnoreCase) >= 0
                : String.Equals(name, description.ClassName, StringComparison.OrdinalIgnoreCase);
        }

        internal static ITextProvider Open(UiaElement element, IntPtr hwnd, Action check, out Action validate)
        {
            var expected = element.GetRuntimeId();
            var classes = NativeCharacterWin32.ClassIdentity(hwnd);
            foreach (var entry in UIAutomationClientsideProviders.UIAutomationClientSideProviders.ClientSideProviderDescriptionTable)
            {
                if (!Matches(entry, classes.NativeClass, false) && !Matches(entry, classes.RealClass, true)) continue;
                check();
                var peer = entry.ClientSideProviderFactoryCallback(hwnd, 0, -4); // CHILDID_SELF, OBJID_CLIENT
                if (peer == null) continue;
                // The fragment root's runtime ID can be null. Use its host
                // HWND and the native root's complete runtime ID instead.
                validate = () =>
                {
                    check();
                    var host = peer.HostRawElementProvider;
                    var native = UiaElement.FromHandle(hwnd);
                    if (expected.Length == 0 || host == null || native == null ||
                        !Equals(host.GetPropertyValue(AutomationElement.NativeWindowHandleProperty.Id), hwnd.ToInt32()) ||
                        !expected.SequenceEqual(element.GetRuntimeId()) || !expected.SequenceEqual(native.GetRuntimeId()) ||
                        element.Current.NativeWindowHandle != hwnd.ToInt32() ||
                        !Equals(peer.GetPropertyValue(AutomationElement.ProcessIdProperty.Id), unchecked((int)Native.PID(hwnd))))
                        throw new NativeFieldUnavailable(
                            "error", "Legacy text proxy identity does not match the native UIA object");
                    if (peer.GetPropertyValue(AutomationElement.IsPasswordProperty.Id) as bool? != false)
                        throw new NativeFieldUnavailable("unsupported", "Legacy text protection state is not readable");
                    check();
                };
                validate();
                var pattern = peer.GetPatternProvider(TextPattern.Pattern.Id) as ITextProvider;
                if (pattern != null) return pattern;
            }
            throw new NativeFieldUnavailable("unsupported", "Neither native nor legacy UIA text proxy exposes TextPattern");
        }
    }
}
