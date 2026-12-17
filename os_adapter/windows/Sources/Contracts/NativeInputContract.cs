// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    internal sealed class NativeInputContract
    {
        internal string Id, Unit, Action, Role, ActionIntent;
        internal bool Supported, Text, Replacement;
        internal bool ExplicitAction;
        internal bool FixedClickChoice;
        internal bool RequireCollapsedExpansion;
        internal Dictionary<string, object> Target;
        internal string[] Within;
        internal NativePointerPlan Pointer;
        internal INativeWindowPoint WindowPoint;
        internal NativeWindowDrag WindowDrag;
        internal Action<Request> CheckScrollViewport;
        internal INativeWindowKeyboardReceiver WindowKeyboard;
        internal INativeWindowKeyboardProvider CommandFallback;
        internal Func<Request, Action> WindowCommand;
        internal KeyboardOffer VirtualKeyboard;
        internal string ContainingViewport;
        internal NativeSelectionInsertOffer SelectionInsert;
        internal INativeAppInsertPinOwner AppInsertPin;
        internal NativeClickOffer Click;
        internal NativeClickPreparationAuthority ClickAuthority;
    }
}
