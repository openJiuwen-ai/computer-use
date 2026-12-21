// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal sealed class WindowsMenuFlow : Form
{
    sealed class SaveDialog : Form
    {
        protected override bool ShowWithoutActivation { get { return true; } }
    }

    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        var main = new WindowsMenuFlow { Text = args[1], StartPosition = FormStartPosition.Manual,
            Bounds = new Rectangle(120, 135, 525, 312) };
        var menu = new MenuStrip();
        var file = new ToolStripMenuItem("File actions");
        var export = new ToolStripMenuItem("Export options");
        var save = new ToolStripMenuItem("Save a copy");
        menu.Items.Add(file);
        file.DropDownItems.Add(export);
        export.DropDownItems.Add(save);
        main.MainMenuStrip = menu;
        main.Controls.Add(menu);
        var original = new TextBox { Text = "unchanged", AccessibleName = "Original field",
            Bounds = new Rectangle(30, 84, 270, 26) };
        main.Controls.Add(original);
        string saved = null;
        int opens = 0, submenus = 0, saves = 0;
        if (args.Length > 2 && args[2] == "forms-point")
        {
            var action = new Button { Text = "Save sample", FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(226, 113, 27), Bounds = new Rectangle(30, 145, 168, 42) };
            action.Click += (s, e) => saves++;
            main.Controls.Add(action);
        }
        file.DropDownOpened += (s, e) => opens++;
        export.DropDownOpened += (s, e) => submenus++;
        SaveDialog popup = null;
        save.Click += (s, e) => {
            popup = new SaveDialog { Text = "Export " + args[1], StartPosition = FormStartPosition.Manual,
                                     Bounds = new Rectangle(180, 210, 420, 175), ShowInTaskbar = false };
            var name = new TextBox { Name = "401", AccessibleName = "File name",
                Text = "default.txt", Bounds = new Rectangle(30, 30, 235, 30) };
            var button = new Button { Text = "Save file", Bounds = new Rectangle(30, 74, 145, 35) };
            button.Click += (b, ev) => {
                saved = name.Text;
                saves++;
                popup.Close();
                popup = null;
            };
            popup.Controls.Add(name);
            popup.Controls.Add(button);
            popup.Show(main);
        };
        var json = new JavaScriptSerializer();
        var timer = new Timer { Interval = 40 };
        timer.Tick += (s, e) => {
            var state = json.Serialize(new {
                hwnd = main.Handle.ToInt64(), popup = popup == null ? 0 : popup.Handle.ToInt64(),
                opens, submenus, saves, saved, menuOpen = file.DropDown.Visible,
                submenuOpen = export.DropDown.Visible, original = original.Text
            });
            try { File.WriteAllText(Path.Combine(args[0], "state"), state); } catch (IOException) { }
        };
        main.Shown += (s, e) => { original.Focus(); timer.Start(); };
        Application.Run(main);
    }
}
