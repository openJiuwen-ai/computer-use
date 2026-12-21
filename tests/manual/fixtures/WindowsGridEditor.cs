// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows.Forms;

// The editing TextBox is created by the grid, reparented on edit, and
// removed on commit. Its lifetime is deliberately different from a cell's.
internal static class WindowsGridEditor
{
    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        var form = new Form { Text = args[1], StartPosition = FormStartPosition.Manual, Bounds = new Rectangle(120, 110, 570, 320) };
        var grid = new DataGridView {
            Name = "lineItems", AccessibleName = "Line items", Dock = DockStyle.Fill, AllowUserToAddRows = false,
            EditMode = DataGridViewEditMode.EditOnKeystrokeOrF2, AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill
        };
        grid.Columns.Add("code", "Code");
        grid.Columns.Add("note", "Note");
        grid.Rows.Add("old", "neighbor");
        grid.Rows.Add("sibling", "untouched");
        form.Controls.Add(grid);
        var serializer = new JavaScriptSerializer();
        int begins = 0, commits = 0, ends = 0;
        grid.CellBeginEdit += (s, e) => begins++;
        grid.CellEndEdit += (s, e) => ends++;
        grid.CellValueChanged += (s, e) => commits++;
        var timer = new Timer { Interval = 30 };
        timer.Tick += (s, e) => {
            var editor = grid.EditingControl;
            var state = new {
                hwnd = form.Handle.ToInt64(), grid = grid.Handle.ToInt64(), begins, commits, ends,
                row = grid.CurrentCell.RowIndex, column = grid.CurrentCell.ColumnIndex,
                editor = editor == null ? 0 : editor.Handle.ToInt64(), editValue = editor == null ? null : editor.Text,
                data = new[] { grid[0,0].Value, grid[1,0].Value, grid[0,1].Value, grid[1,1].Value }
            };
            try { File.WriteAllText(Path.Combine(args[0], "state"), serializer.Serialize(state)); } catch (IOException) { }
        };
        form.Shown += (s, e) => {
            grid.CurrentCell = grid[0,0];
            grid.Focus();
            timer.Start();
        };
        Application.Run(form);
    }
}
