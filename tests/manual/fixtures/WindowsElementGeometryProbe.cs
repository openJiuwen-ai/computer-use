// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.IO;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Automation.Provider;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;

internal static class WindowsElementGeometryProbe
{
    sealed class Row : Grid
    {
        internal string Mode = "normal", ProbeDirectory;
        internal bool Revealed, Withdrawn;
        internal bool FormCase { get { return Mode == "withdrawn" || Mode == "delayed" || Mode == "pixel" || Mode == "blocked"; } }
        internal Action SelectRow;
        internal int SemanticEntries;
        internal int BoundsReads, PointReads, OffscreenReads, Reveals;
        protected override AutomationPeer OnCreateAutomationPeer() { return new RowPeer(this); }
        internal Point Center() { return PointToScreen(new Point(ActualWidth / 2, ActualHeight / 2)); }
    }

    sealed class RowPeer : FrameworkElementAutomationPeer, IScrollItemProvider, ISelectionItemProvider
    {
        readonly Row row;
        internal RowPeer(Row row) : base(row) { this.row = row; }
        protected override string GetNameCore() { return "Original row"; }
        protected override string GetClassNameCore() { return "GeometryRow"; }
        protected override AutomationControlType GetAutomationControlTypeCore() { return row.FormCase ? AutomationControlType.ListItem : AutomationControlType.Custom; }
        protected override Rect GetBoundingRectangleCore()
        {
            row.BoundsReads++;
            return row.Mode == "bounds" ? Rect.Empty : base.GetBoundingRectangleCore();
        }
        protected override Point GetClickablePointCore() { row.PointReads++; return row.Center(); }
        protected override bool IsOffscreenCore()
        {
            row.OffscreenReads++;
            return row.Mode == "offscreen" && !row.Revealed || base.IsOffscreenCore();
        }
        public override object GetPattern(PatternInterface pattern)
        {
            if (pattern == PatternInterface.SelectionItem && row.FormCase && !row.Withdrawn) return this;
            return pattern == PatternInterface.ScrollItem && row.Mode == "offscreen" ? this : base.GetPattern(pattern);
        }
        public void Select()
        {
            row.SemanticEntries++;
            if (row.Mode == "blocked")
            {
                File.WriteAllText(Path.Combine(row.ProbeDirectory, "entered-select"), "entered");
                Thread.Sleep(2500);
            }
            row.SelectRow();
        }
        public void AddToSelection() { Select(); }
        public void RemoveFromSelection() { throw new InvalidOperationException(); }
        public bool IsSelected { get { return row.SemanticEntries != 0; } }
        public IRawElementProviderSimple SelectionContainer { get { return null; } }
        public void ScrollIntoView()
        {
            row.Reveals++;
            row.Revealed = true;
            row.IsHitTestVisible = true;
            InvalidatePeer();
        }
    }

    [STAThread]
    static void Main(string[] args)
    {
        var directory = args[0];
        var window = new Window { Title = args[1], Width = 460, Height = 240,
                                  WindowStartupLocation = WindowStartupLocation.CenterScreen };
        var row = new Row { Background = Brushes.Bisque, Width = 300, Height = 90, ProbeDirectory = directory };
        var child = new Button { Content = "Independent button", Width = 90, Height = 34,
                                 HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
                                 Visibility = Visibility.Collapsed };
        row.Children.Add(child);
        window.Content = row;
        int downs = 0, ups = 0, childActions = 0, selections = 0, forms = 0, submissions = 0;
        row.SelectRow = delegate {
            selections++;
            var delay = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(450) };
            delay.Tick += delegate {
                delay.Stop();
                var form = new Window { Title = args[1] + " details", Width = 320, Height = 150, Owner = window };
                var submit = new Button { Content = "Submit" };
                AutomationProperties.SetName(submit, "Submit original form");
                submit.Click += delegate { submissions++; };
                form.Content = submit;
                forms++;
                form.Show();
            };
            delay.Start();
        };
        row.PreviewMouseLeftButtonDown += (s, e) =>
        {
            if (!(e.OriginalSource == child || child.IsAncestorOf((DependencyObject)e.OriginalSource))) downs++;
        };
        row.PreviewMouseLeftButtonUp += (s, e) =>
        {
            if (!(e.OriginalSource == child || child.IsAncestorOf((DependencyObject)e.OriginalSource)))
            {
                ups++;
                if (row.FormCase) row.SelectRow();
            }
        };
        child.Click += delegate { childActions++; };
        var app = new Application();
        var deadline = DateTime.UtcNow.AddSeconds(90);
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(40) };
        var json = new JavaScriptSerializer();
        timer.Tick += delegate
        {
            if (File.Exists(Path.Combine(directory, "stop")) || DateTime.UtcNow >= deadline) { app.Shutdown(); return; }
            if (row.Mode == "normal" && File.Exists(Path.Combine(directory, "arm")))
            {
                row.Mode = args[2];
                if (row.Mode == "nested" || row.FormCase) child.Visibility = Visibility.Visible;
                if (row.FormCase && row.Mode != "pixel") { child.Width = row.Width; child.Height = row.Height; }
                if (row.Mode == "offscreen") row.IsHitTestVisible = false;
                var peer = UIElementAutomationPeer.FromElement(row);
                if (peer != null) peer.InvalidatePeer();
            }
            if (!row.Withdrawn && row.FormCase && File.Exists(Path.Combine(directory, "withdraw")))
            {
                row.Withdrawn = true;
                child.Width = 90; child.Height = 34;
                var peer = UIElementAutomationPeer.FromElement(row);
                if (peer != null) peer.InvalidatePeer();
            }
            var state = new { mode = row.Mode, downs, ups, childActions, selections, forms, submissions,
                              withdrawn = row.Withdrawn, semanticEntries = row.SemanticEntries, reveals = row.Reveals, boundsReads = row.BoundsReads,
                              pointReads = row.PointReads, offscreenReads = row.OffscreenReads, revealed = row.Revealed,
                              foreground = window.IsActive, centerX = row.Center().X, centerY = row.Center().Y };
            string path = Path.Combine(directory, "state.json");
            try
            {
                File.WriteAllText(path + ".next", json.Serialize(state));
                if (File.Exists(path)) File.Replace(path + ".next", path, null);
                else File.Move(path + ".next", path);
            }
            catch (IOException) {}
        };
        window.Loaded += delegate { window.Activate(); timer.Start(); };
        app.Run(window);
    }
}
