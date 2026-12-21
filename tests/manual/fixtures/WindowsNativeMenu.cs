// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

// The WinForms pump only hosts an ordinary USER32 menu and native controls.
// Save records the requested name in memory. No user documents are opened.
internal sealed class WindowsNativeMenu : NativeWindow
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr CreateWindowEx(int ex, string cls, string title, int style, int x, int y, int w, int h,
                                         IntPtr parent, IntPtr id, IntPtr module, IntPtr data);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int size);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr SendMessage(IntPtr handle, uint message, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern IntPtr CreateMenu();
    [DllImport("user32.dll")] static extern IntPtr CreatePopupMenu();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern bool AppendMenu(IntPtr menu, uint flags, IntPtr item, string name);
    [DllImport("user32.dll")] static extern bool SetMenu(IntPtr hwnd, IntPtr menu);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int command);
    [DllImport("user32.dll")] static extern IntPtr SetFocus(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr value);

    static IntPtr Child(IntPtr owner, int id, string cls, string text, int x, int y, int w, int h, int style)
    {
        IntPtr child = CreateWindowEx(0, cls, text, 0x50000000 | style, x, y, w, h, owner,
                                      new IntPtr(id), IntPtr.Zero, IntPtr.Zero);
        if (child == IntPtr.Zero) throw new InvalidOperationException(cls);
        return child;
    }

    static string Value(IntPtr hwnd)
    {
        var text = new StringBuilder(8192);
        GetWindowText(hwnd, text, text.Capacity);
        return text.ToString();
    }

    sealed class Export : NativeWindow
    {
        readonly WindowsNativeMenu owner;
        readonly IntPtr name;
        public Export(WindowsNativeMenu owner)
        {
            this.owner = owner;
            CreateHandle(new CreateParams {
                Caption = "Export " + owner.title, Parent = owner.Handle, Style = 0x00c80000,
                X = 160, Y = 170, Width = 380, Height = 180
            });
            Child(Handle, 0, "Static", "File name", 20, 16, 150, 25, 0);
            name = Child(Handle, 401, "Edit", "default.txt", 20, 44, 270, 25, 0x810080);
            Child(Handle, 402, "Button", "Save file", 20, 83, 155, 32, 0x10000);
            ShowWindow(Handle, 4);
        }
        protected override void WndProc(ref Message message)
        {
            if (message.Msg == 0x111 && (message.WParam.ToInt64() & 65535) == 402)
            {
                owner.saved = Value(name);
                owner.saves++;
                owner.dialog = null;
                DestroyHandle();
                return;
            }
            base.WndProc(ref message);
        }
    }

    string title, saved;
    int opens, submenus, saves, pressed, edits, unexpected, disabledHighlight, command;
    readonly bool focusEditor;
    bool menuOpen, submenuOpen;
    IntPtr file, export, editor, combo;
    Export dialog;

    WindowsNativeMenu(string caption, string scenario)
    {
        title = caption;
        focusEditor = scenario == "menu-focus";
        CreateHandle(new CreateParams { Caption = caption, Style = 0x00cf0000, X = 50, Y = 80,
                                        Width = 495, Height = 345 });
        var menu = CreateMenu();
        file = CreatePopupMenu();
        export = CreatePopupMenu();
        if (scenario == "menu-traverse")
        {
            IntPtr unrelated = CreatePopupMenu();
            AppendMenu(unrelated, 0, new IntPtr(504), "Do not activate");
            AppendMenu(menu, 16, unrelated, "&Other actions");
            AppendMenu(file, 0, new IntPtr(505), "Another action");
            AppendMenu(file, 0x800, IntPtr.Zero, null);
            AppendMenu(export, 1, new IntPtr(506), "Unavailable copy");
            AppendMenu(export, 0, new IntPtr(507), "Another copy");
            AppendMenu(export, 0x800, IntPtr.Zero, null);
        }
        AppendMenu(export, 0, new IntPtr(503), "Save a copy");
        AppendMenu(file, 16, export, "Export options");
        if (scenario == "menu-parent") AppendMenu(file, 0, new IntPtr(508), "Save from parent");
        AppendMenu(menu, 16, file, "&File actions");
        SetMenu(Handle, menu);
        Child(Handle, 0, "Static", "Original text", 30, 16, 160, 24, 0);
        editor = Child(Handle, 301, "Edit", "abc", 30, 44, 320, 27, 0x810080);
        Child(Handle, 0, "Static", "Editable format", 30, 92, 180, 27, 0);
        combo = Child(Handle, 302, "ComboBox", "", 30, 122, 320, 130, 0x10002);
        Child(Handle, 303, "Button", "Apply format", 30, 170, 180, 42, 0x10000);
        edits = 0;
        ShowWindow(Handle, 1);
        SetFocus(editor);
    }

    protected override void WndProc(ref Message m)
    {
        if (m.Msg == 7 && focusEditor && editor != IntPtr.Zero)
        {
            SetFocus(editor);
            return;
        }
        if (m.Msg == 0x117 && m.WParam == file) { opens++; menuOpen = true; }
        if (m.Msg == 0x117 && m.WParam == export) { submenus++; submenuOpen = true; }
        if (m.Msg == 0x125 && m.WParam == export) submenuOpen = false;
        if (m.Msg == 0x11f && m.LParam == export && (m.WParam.ToInt64() & 65535) == 506)
        {
            int flags = (int)(m.WParam.ToInt64() >> 16);
            if ((flags & 0x80) != 0 && (flags & 3) != 0) disabledHighlight++;
        }
        if (m.Msg == 0x125 && m.WParam == file) menuOpen = false;
        if (m.Msg == 0x111)
        {
            int id = (int)(m.WParam.ToInt64() & 65535);
            int notification = (int)(m.WParam.ToInt64() >> 16);
            if (id == 301 && notification == 0x300) edits++;
            if (id == 303 && notification == 0) pressed++;
            if (id >= 504 && id <= 507) unexpected++;
            if (id == 503 || id == 508)
            {
                if (command != 0) unexpected++;
                command = id;
                if (dialog == null) dialog = new Export(this);
            }
        }
        base.WndProc(ref m);
    }

    [STAThread]
    static void Main(string[] args)
    {
        SetProcessDpiAwarenessContext(new IntPtr(-4));
        Application.EnableVisualStyles();
        var window = new WindowsNativeMenu(args[1], args.Length > 2 ? args[2] : "");
        var timer = new Timer { Interval = 50 };
        var json = new JavaScriptSerializer();
        timer.Tick += (s, e) => {
            var data = json.Serialize(new {
                hwnd = window.Handle.ToInt64(), popup = window.dialog == null ? 0 : window.dialog.Handle.ToInt64(),
                window.opens, window.submenus, window.menuOpen, window.submenuOpen, window.command, window.saves, window.saved,
                editor = ((IntPtr)window.editor).ToInt64(), selection = SendMessage(window.editor, 0xB0, IntPtr.Zero, IntPtr.Zero).ToInt64(),
                window.pressed, window.edits, window.unexpected, window.disabledHighlight,
                text = Value(window.editor), combo = Value(window.combo)
            });
            try { File.WriteAllText(Path.Combine(args[0], "state"), data); } catch (IOException) { }
        };
        timer.Start();
        Application.Run();
    }
}
