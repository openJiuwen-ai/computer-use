// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

// Ordinary, independently started test windows. Only the application calls
// SetCapture or ReleaseCapture. The SDK cannot see the private test channel.
internal sealed class WindowsDirectedInput : Form, IMessageFilter
{
    // Observe only this fixture's own UI queue. A stale GetMessagePos
    // can mean either a late thread MOVE or a later, unrelated message.
    int queued, lastMove, moves, lastMessage, markerPosition, lastPosition;
    public bool PreFilterMessage(ref Message message)
    {
        if (!observing) return false;
        queued++;
        lastMessage = message.Msg;
        lastPosition = GetMessagePos();
        if (message.HWnd == IntPtr.Zero && message.Msg == 0x200)
        {
            moves++;
            lastMove = queued;
            markerPosition = lastPosition;
            // A sent WM_NULL can run before the posted marker is retrieved.
            // Observe actual dequeue here instead of assuming a turn order.
            if (mode == "capture-at-marker" && !fired && GetKeyState(1) < 0 && GetCapture() == IntPtr.Zero)
            {
                fired = true;
                trace.Add("filter-enter");
                SetCapture(a.Handle);
                claimed = GetCapture().ToInt64();
                trace.Add("filter-exit:" + claimed);
            }
        }
        return false;
    }

    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point p);
    [DllImport("user32.dll")] static extern bool GetCursorPos(out Point p);
    [DllImport("user32.dll")] static extern bool GetPhysicalCursorPos(out Point p);
    [DllImport("user32.dll")] static extern int GetMessagePos();
    [DllImport("user32.dll")] static extern int GetMessageTime();
    [DllImport("user32.dll")] static extern uint InSendMessageEx(IntPtr reserved);
    [DllImport("user32.dll")] static extern IntPtr GetFocus();
    [DllImport("user32.dll")] static extern IntPtr SetFocus(IntPtr window);
    [DllImport("user32.dll")] static extern IntPtr GetCapture();
    [DllImport("user32.dll")] static extern IntPtr SetCapture(IntPtr window);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern short GetKeyState(int key);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] static extern bool GetKeyboardState([Out] byte[] state);

    // No registration or SDK dependency. In the nested case, take a separate
    // non-input message from this test window's own queue. MSG.pt is independent
    // evidence of the position belonging to the new last retrieved message.
    [StructLayout(LayoutKind.Sequential)]
    struct NativeMessage
    {
        internal IntPtr window;
        internal uint message;
        internal IntPtr wParam, lParam;
        internal uint time;
        internal Point pt;
        internal uint reserved;
    }
    [DllImport("user32.dll", EntryPoint = "PostMessageW")]
    static extern bool PostMessage(IntPtr window, uint msg, IntPtr wp, IntPtr lp);
    [DllImport("user32.dll", EntryPoint = "PeekMessageW")]
    static extern bool PeekMessage(out NativeMessage msg, IntPtr hwnd, uint min, uint max, uint remove);

    static int[] Unpack(int position)
    {
        return new[] { (int)(short)position, (int)(short)(position >> 16) };
    }

    object ReadNextMessage()
    {
        const uint own = 0x8000 + 123;
        NativeMessage message;
        if (!PostMessage(Handle, own, IntPtr.Zero, IntPtr.Zero) ||
            !PeekMessage(out message, Handle, own, own, 1))
            return null;
        int position = GetMessagePos();
        return new { id = message.message, point = new[] { message.pt.X, message.pt.Y }, time = message.time,
                     messagePoint = Unpack(position), messageTime = unchecked((uint)GetMessageTime()) };
    }

    object SampleHit(int x, int y, IntPtr expected)
    {
        var point = PointToScreen(new Point(x, y));
        return new { point = new[] { point.X, point.Y }, hit = WindowFromPoint(point).ToInt64(),
                     expected = expected.ToInt64() };
    }

    // A second top-level window and a popup on the same UI thread are
    // intentionally different from capture A and B and from the point hit.
    Form popup, peer;
    Point[] probes;
    long[] expectedHits;
    void AddProbes()
    {
        var disabled = new Panel { Enabled = false, Bounds = new Rectangle(10, 125, 70, 30) };
        var hidden = new Panel { Visible = false, Bounds = new Rectangle(100, 125, 70, 30) };
        Controls.Add(disabled);
        Controls.Add(hidden);
        peer = new Form { StartPosition = FormStartPosition.Manual, ShowInTaskbar = false,
                          FormBorderStyle = FormBorderStyle.None, Bounds = new Rectangle(Right + 25, Top, 100, 100) };
        popup = new Form { StartPosition = FormStartPosition.Manual, ShowInTaskbar = false,
                           FormBorderStyle = FormBorderStyle.None,
                           Bounds = new Rectangle(PointToScreen(new Point(390, 116)), new Size(80, 42)) };
        peer.Show();
        popup.Show(this);
        Activate();
        probes = new[] { PointToScreen(new Point(100, 80)), PointToScreen(new Point(65, 215)),
                         PointToScreen(new Point(275, 215)), PointToScreen(new Point(35, 135)),
                         PointToScreen(new Point(135, 135)), popup.PointToScreen(new Point(30, 20)),
                         peer.PointToScreen(new Point(25, 25)) };
        expectedHits = new[] { Handle.ToInt64(), a.Handle.ToInt64(), b.Handle.ToInt64(), Handle.ToInt64(),
                               Handle.ToInt64(), popup.Handle.ToInt64(), peer.Handle.ToInt64() };
    }

    object Probe()
    {
        Point point;
        bool ok = GetCursorPos(out point);
        return new { cursor = ok ? new[] { point.X, point.Y } : null, hit = Array.ConvertAll(probes,
                        p => WindowFromPoint(p).ToInt64()), asyncLeft = GetAsyncKeyState(1) < 0,
                     left = GetKeyState(1) < 0, capture = GetCapture().ToInt64() };
    }

    sealed class Pad : Panel
    {
        internal WindowsDirectedInput Owner;
        protected override void WndProc(ref Message m)
        {
            if (Owner == null || !Owner.Accept(Name, ref m)) base.WndProc(ref m);
        }
    }

    // Only the opt-in foreground navigation test uses this editor. A lost End
    // need not change the text if the caret was already at the end.
    sealed class NavigationCover : TextBox
    {
        internal int Presses, Releases, Characters, Unpaired;
        int stage;
        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x100 && m.WParam.ToInt64() == (int)Keys.End)
            {
                Presses++;
                stage = stage == 0 ? 1 : -1;
            }
            if (m.Msg == 0x101 && m.WParam.ToInt64() == (int)Keys.End)
            {
                Releases++;
                stage = stage == 1 ? 2 : -1;
            }
            if (m.Msg == 0x102)
            {
                Characters++;
                if (stage != 2) Unpaired++;
                stage = 0;
            }
            base.WndProc(ref m);
        }
    }

    sealed class Editor : TextBox
    {
        internal WindowsDirectedInput Owner;
        bool signalled;
        protected override void WndProc(ref Message m)
        {
            if (Owner != null && Owner.observing && m.Msg == 0x302)
            {
                Owner.events.Add(new { id = m.Msg });
                if (Owner.EmptyAtStart)
                {
                    // The harness can start a competing reader after WM_PASTE
                    // enters the real edit procedure. Never fake its result.
                    Reply(new { entering = m.Msg, length = TextLength });
                    if (!Owner.consume.WaitOne(2000)) throw new TimeoutException("Test reader did not respond");
                    base.WndProc(ref m);
                    Reply(new { consumed = TextLength });
                    return;
                }
                if (Owner.mode == "paste-deleted")
                {
                    // Reproduce the selection-only outcome after a clipboard read failed.
                    SelectedText = String.Empty;
                    return;
                }
                if (Owner.mode.StartsWith("paste-late-", StringComparison.Ordinal))
                {
                    // The sender can die while the recipient has entered
                    // WM_PASTE but has not opened the clipboard yet.
                    Reply(new { entering = m.Msg, length = TextLength });
                    Thread.Sleep(Owner.mode == "paste-late-timeout" ? 920 : 365);
                    base.WndProc(ref m);
                    return;
                }
                base.WndProc(ref m);
                if (Owner.mode == "paste-copy") Clipboard.SetText("Concurrent copy " + Owner.Text);
                Reply(new { entering = m.Msg, length = TextLength });
                Thread.Sleep(390);
                return;
            }
            if (Owner != null && Owner.observing && (m.Msg == 0x100 || m.Msg == 0x101 || m.Msg == 0x102))
            {
                Owner.events.Add(new { id = m.Msg, value = m.WParam.ToInt32(),
                    space = GetKeyState(32) < 0, asyncSpace = GetAsyncKeyState(32) < 0,
                    ctrl = GetKeyState(17) < 0, shift = GetKeyState(16) < 0,
                    alt = GetKeyState(18) < 0 || GetKeyState(164) < 0 || GetKeyState(165) < 0,
                    leftShift = GetKeyState(160) < 0, rightShift = GetKeyState(161) < 0,
                    leftCtrl = GetKeyState(162) < 0, rightCtrl = GetKeyState(163) < 0,
                    arrow = GetKeyState(39) < 0, physical = GetAsyncKeyState(39) < 0 });
                if (!signalled && Owner.mode != "key-modifiers")
                {
                    signalled = true;
                    Reply(new { entering = m.Msg });
                    Thread.Sleep(140);
                }
            }
            base.WndProc(ref m);
        }
    }

    // Synchronize with the test thread from inside DOWN or MOVE. Keep the
    // window procedure blocked only until the covering editor has acted.
    readonly ManualResetEventSlim resume = new ManualResetEventSlim(false);
    bool paused, continued, frontAtReturn, fired, buttonAtReturn;
    long claimed;
    void Pause(int id)
    {
        paused = true;
        Reply(new { entering = id, capture = GetCapture().ToInt64(), down, left = GetKeyState(1) < 0 });
        continued = resume.Wait(780);
        frontAtReturn = continued && GetForegroundWindow() == Handle;
        if (mode == "foreground-during") buttonAtReturn = GetKeyState(1) < 0;
    }

    readonly List<object> events = new List<object>();
    readonly List<string> trace = new List<string>();
    readonly Pad a, b;
    readonly Editor field;
    readonly NavigationCover navigation;
    readonly string mode;
    bool Surface { get { return mode.StartsWith("surface", StringComparison.Ordinal); } }
    readonly ManualResetEvent consume = new ManualResetEvent(false);
    bool EmptyAtStart { get { return mode == "paste-blocked" || mode == "paste-empty"; } }
    bool down, switched, observing, notified, earlyFocus, alreadyReleased;
    int lost;

    static void Reply(object result)
    {
        Console.WriteLine(new JavaScriptSerializer().Serialize(result));
        Console.Out.Flush();
    }

    WindowsDirectedInput(string title, string mode)
    {
        this.mode = mode;
        Text = title;
        StartPosition = FormStartPosition.Manual;
        Location = new Point(100, 100);
        ClientSize = new Size(540, 320);
        BackColor = Color.White;
        if (mode == "cover" || mode == "navigation-cover")
        {
            if (mode == "navigation-cover") navigation = new NavigationCover { WordWrap = false };
            TextBox editor = navigation ?? new TextBox();
            editor.Multiline = true;
            editor.Dock = DockStyle.Fill;
            Controls.Add(editor);
            editor.LostFocus += (s, e) => { if (observing) lost++; };
            Deactivate += (s, e) => { if (observing) lost++; };
            Shown += (s, e) => { Activate(); editor.Focus(); };
        }
        else if (mode == "key-crash" || mode == "owner-crash" || mode == "key-modifiers" || mode == "text-takeover" ||
                 mode.StartsWith("paste-", StringComparison.Ordinal))
        {
            field = new Editor { Owner = this, AccessibleName = "Directed editor", Text = EmptyAtStart ? "" : "abcdef",
                                 Bounds = new Rectangle(30, 80, 400, 32) };
            Controls.Add(field);
            Shown += (s, e) => field.Select(0, 0);
        }
        else
        {
            a = new Pad { Owner = this, Name = "A", Bounds = new Rectangle(50, 190, 160, 80) };
            b = new Pad { Owner = this, Name = "B", Bounds = new Rectangle(260, 190, 160, 80) };
            if (!Surface) { Controls.Add(a); Controls.Add(b); }
            Paint += (s, e) => {
                e.Graphics.FillRectangle(Brushes.DodgerBlue, 90, 70, 24, 24);
                e.Graphics.FillRectangle(Brushes.OrangeRed, 370, 70, 24, 24);
            };
        }
        Shown += (s, e) => {
            if (mode == "probes") AddProbes();
            Reply(new { window = Handle.ToInt64(), pid = System.Diagnostics.Process.GetCurrentProcess().Id });
            new Thread(Read) { IsBackground = true }.Start();
        };
    }

    void Read()
    {
        string line;
        while ((line = Console.ReadLine()) != null)
        {
            if (line == "consume" && EmptyAtStart) { consume.Set(); continue; }
            if (line == "resume-step")
            {
                Reply(new { opened = true });
                resume.Set();
                continue;
            }
            string command = line;
            if (mode == "probes" && command == "probe")
            {
                var background = Probe();
                Invoke(new Action(() => Reply(new { background, ui = Probe(), expectedHits,
                    points = Array.ConvertAll(probes, p => new[] { p.X, p.Y }), active = GetForegroundWindow() == Handle })));
                continue;
            }
            Invoke(new Action(() => {
                if (command == "navigation" && navigation != null)
                {
                    Reply(new { navigation.Presses, navigation.Releases, navigation.Characters, navigation.Unpaired,
                        exact = navigation.Text == new string('x', navigation.Characters),
                        length = navigation.TextLength, edit = navigation.Handle.ToInt64(), lost,
                        focus = navigation.Focused && GetForegroundWindow() == Handle });
                    return;
                }
                if (command.StartsWith("take ")) SetForegroundWindow(new IntPtr(Int64.Parse(command.Substring(5))));
                if (command == "aside" && mode == "cover")
                    Bounds = new Rectangle(Screen.PrimaryScreen.WorkingArea.Right - 230, 15, 215, 180);
                if (command == "begin")
                {
                    if (mode == "key-modifiers") field.Select(0, 0);
                    if (field != null && mode.StartsWith("paste-", StringComparison.Ordinal) && !EmptyAtStart)
                        field.Select(3, 3);
                    queued = lastMove = moves = lastMessage = markerPosition = lastPosition = 0;
                    observing = true;
                    events.Clear();
                    trace.Clear();
                }
                if (command == "recapture")
                {
                    ReleaseCapture();
                    down = false;
                    SetCapture(mode == "new-receiver" ? b.Handle : a.Handle);
                }
                if (command == "release") ReleaseCapture();
                if (command == "end") observing = false;
                var marker = PointToScreen(new Point(100, 80));
                Reply(new { events, trace, down, earlyFocus, alreadyReleased, continued, frontAtReturn, buttonAtReturn, claimed, fired, moves,
                            x = marker.X, y = marker.Y, ctrl = GetKeyState(17) < 0, shift = GetKeyState(16) < 0,
                            alt = GetKeyState(18) < 0, arrow = GetKeyState(39) < 0, length = field == null ? 0 : field.TextLength,
                            selection = mode == "key-modifiers" ? new[] { field.SelectionStart, field.SelectionLength } : null,
                            spaces = mode == "key-modifiers" && field.Text.StartsWith(" ", StringComparison.Ordinal),
                            matched = field != null && command.StartsWith("check ") && field.Text == command.Substring(6),
                            capture = GetCapture().ToInt64(), left = GetKeyState(1) < 0,
                            lost, active = GetForegroundWindow() == Handle, focus = ContainsFocus });
            }));
        }
        BeginInvoke(new Action(Close));
    }

    protected override void WndProc(ref Message m)
    {
        if (observing && paused && !fired && mode.StartsWith("flight-", StringComparison.Ordinal) &&
            m.Msg == 6 && (m.WParam.ToInt64() & 0xffff) != 0)
        {
            fired = true;
            if (!mode.EndsWith("-original", StringComparison.Ordinal))
            {
                // The incoming user starts a new interaction, possibly
                // using the exact child which held the previous capture.
                down = false;
                ReleaseCapture();
                SetCapture(mode.EndsWith("-same", StringComparison.Ordinal) ? a.Handle : b.Handle);
                claimed = GetCapture().ToInt64();
            }
        }
        if (mode.StartsWith("activation-", StringComparison.Ordinal) && observing && down &&
            m.Msg == 6 && (m.WParam.ToInt64() & 0xffff) != 0)
        {
            // Foreground notification can precede the application's own
            // release. A cancel queued here can hit a NEW capture on A.
            if (mode == "activation-late-focus-same")
            {
                SetFocus(a.Handle);
                earlyFocus = GetFocus() == a.Handle;
            }
            // Allow the foreground transition and the following F24 input to
            // be observed separately before this test drops the old capture.
            if (mode.StartsWith("activation-late-", StringComparison.Ordinal)) Thread.Sleep(80);
            // The empty interval alone cannot tell the sender whether
            // this activation ends the drag or starts a new interaction.
            alreadyReleased = GetCapture() == IntPtr.Zero;
            down = false;
            ReleaseCapture();
            if (mode == "activation-capture" || mode == "activation-vacant" || mode == "activation-late-vacant")
                SetCapture(b.Handle);
            else
            {
                if (!mode.Contains("-instant-")) Thread.Sleep(30);
                if (mode.EndsWith("-same", StringComparison.Ordinal)) SetCapture(a.Handle);
            }
        }
        if (!Accept("root", ref m)) base.WndProc(ref m);
    }

    bool Accept(string name, ref Message message)
    {
        int id = message.Msg;
        if (mode == "surface-buttons" && observing && id >= 0x201 && id <= 0x209)
        {
            events.Add(new { name, id, send = InSendMessageEx(IntPtr.Zero), buttons = message.WParam.ToInt64() });
            return true;
        }
        if (mode == "surface-blocked" && observing && !fired && name == "root" && id == 0 && GetKeyState(1) < 0)
        {
            fired = true;
            Thread.Sleep(800);
        }
        // Simulate the application starting a different interaction during
        // an otherwise harmless queue turn, before the addressed DOWN.
        if (observing && mode.StartsWith("capture-", StringComparison.Ordinal) &&
            (id == 0 || id == 0x201 || id == 0x202 || id == 0x215))
            trace.Add(name + ":" + id + ":" + moves + ":" + GetCapture().ToInt64());
        if (mode == "capture-at-turn" && observing && !fired && id == 0 &&
            name == "root" && GetKeyState(1) < 0 && GetCapture() == IntPtr.Zero)
        {
            fired = true;
            SetCapture(a.Handle);
            claimed = GetCapture().ToInt64();
        }
        bool wheel = id == 0x20a || id == 0x20e;
        if (!observing || mode == "cover" || id != 0x201 && id != 0x202 && id != 0x203 && id != 0x1f && id != 0x215 &&
            !(id == 0x200 && down) && !((mode == "modifiers" || mode == "positions") && wheel)) return false;
        var table = new byte[256];
        bool valid = GetKeyboardState(table);
        var cursor = Cursor.Position;
        bool keys = false, keysInTable = false;
        if (mode == "modifiers")
        {
            foreach (int code in new[] { 16, 17, 18, 160, 161, 162, 163, 164, 165 })
            {
                keys |= GetKeyState(code) < 0;
                keysInTable |= (table[code] & 128) != 0;
            }
        }
        if ((Surface || mode == "positions" || mode == "nested-positions" || mode == "probes") &&
            (id == 0x200 || id == 0x201 || id == 0x202 || wheel))
        {
            int position = GetMessagePos();
            Point current, physical;
            bool read = GetCursorPos(out current);
            bool readPhysical = GetPhysicalCursorPos(out physical);
            int value = message.LParam.ToInt32();
            var encoded = new Point((short)value, (short)(value >> 16));
            var point = wheel ? encoded : Control.FromHandle(message.HWnd).PointToScreen(encoded);
            var local = PointToClient(point);
            events.Add(new { name, id, point = new[] { point.X, point.Y }, local = new[] { local.X, local.Y },
                             messagePoint = Unpack(position), cursorPoint = read ? new[] { current.X, current.Y } : null,
                             physicalPoint = readPhysical ? new[] { physical.X, physical.Y } : null,
                             hit = WindowFromPoint(point).ToInt64(), messageTime = unchecked((uint)GetMessageTime()),
                             hits = mode == "nested-positions" ? new[] { SampleHit(100, 80, Handle),
                                        SampleHit(65, 215, a.Handle), SampleHit(275, 215, b.Handle) } : null,
                             recipient = message.HWnd.ToInt64(), capture = GetCapture().ToInt64(),
                             send = InSendMessageEx(IntPtr.Zero), buttons = message.WParam.ToInt64(),
                             left = GetKeyState(1) < 0, table = valid && (table[1] & 128) != 0,
                             asyncLeft = GetAsyncKeyState(1) < 0,
                             queued, moves, lastMove, lastMessage, markerPosition, lastPosition,
                             nested = mode == "nested-positions" ? ReadNextMessage() : null });
        }
        else events.Add(new { name, id, left = GetKeyState(1) < 0, table = valid && (table[1] & 128) != 0,
                         keys, keysInTable, valid,
                         physical = GetAsyncKeyState(1) < 0, x = cursor.X, y = cursor.Y });
        if (id == 0x1f)
        {
            if (mode == "ignore-cancel") return true;
            down = false;
            if (mode == "cancel-transfer" || mode == "cancel-same")
            {
                // The recipient may start a new interaction before the
                // synchronous WM_CANCELMODE even returns to the sender.
                ReleaseCapture();
                SetCapture(mode == "cancel-transfer" ? b.Handle : a.Handle);
                return true;
            }
            return false;
        }
        if (id == 0x215)
        {
            if (mode == "ignore-cancel" && message.LParam == IntPtr.Zero) down = false;
            return false;
        }
        if (id == 0x201)
        {
            down = true;
            if (mode == "late-capture")
            {
                Reply(new { entering = id });
                Thread.Sleep(1350);
            }
            // In these cases capture starts later, either inside MOVE or
            // independently between the SDK's calls.
            if (!mode.Contains("vacant")) SetCapture(Surface ? Handle : a.Handle);
            if (mode == "surface-busy")
            {
                // Having acquired capture does not mean the WndProc is done
                // consulting the queue's synchronous button state.
                Thread.Sleep(135);
                buttonAtReturn = GetKeyState(1) < 0;
            }
            if (mode == "foreground-during" || mode.StartsWith("flight-press-", StringComparison.Ordinal) ||
                mode.StartsWith("flight-click-", StringComparison.Ordinal)) Pause(id);
            if (mode == "busy-capture")
            {
                Reply(new { entering = id });
                Thread.Sleep(1350);
            }
        }
        if (id == 0x200 && mode == "vacant-move" && !switched)
        {
            switched = true;
            SetCapture(a.Handle);
            return true;
        }
        if (id == 0x200 && name == "A" && !switched)
        {
            switched = true;
            if (mode.StartsWith("flight-", StringComparison.Ordinal))
            {
                if (!paused && mode.StartsWith("flight-move-", StringComparison.Ordinal)) Pause(id);
                return true;
            }
            if (mode == "cancel-transfer" || mode == "cancel-same") return true;
            if (mode == "renew")
            {
                // A legitimate renewal during this MOVE can also generate
                // an asynchronous end notification for the same HWND.
                ReleaseCapture();
                SetCapture(a.Handle);
            }
            else if (mode == "drop") ReleaseCapture();
            else SetCapture(b.Handle);
        }
        if (id == 0x202)
        {
            if (mode == "unconfirmed-up")
            {
                Thread.Sleep(780);
                return true;
            }
            down = false;
            ReleaseCapture();
            if (mode == "between-clicks" && !notified)
            {
                notified = true;
                Reply(new { entering = id });
                Thread.Sleep(260);
            }
        }
        return true;
    }

    [STAThread] static void Main(string[] args)
    {
        int context = -4;
        if (args[1] == "positions-unaware")
        {
            context = -1;
            args[1] = "positions";
        }
        if (!SetProcessDpiAwarenessContext(new IntPtr(context)) && context != -4)
            throw new InvalidOperationException("The fixture could not select its DPI awareness.");
        bool cover = args[1] == "cover-screen";
        var form = new WindowsDirectedInput(args[0], cover ? "cover" : args[1]);
        if (cover) form.WindowState = FormWindowState.Maximized;
        if (args[1] == "positions" || args[1] == "nested-positions" || args[1] == "capture-at-turn" ||
            args[1] == "capture-at-marker" || form.Surface)
            Application.AddMessageFilter(form);
        Application.Run(form);
    }
}
