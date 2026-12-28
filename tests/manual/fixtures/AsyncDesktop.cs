// A disposable, unprivileged target for the desktop agent. Each instance records
// the real UI events so a successful input receipt alone cannot pass the test.
using System;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

class AsyncDesktop
{
    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        var form = new Form {
            Text = args[0], ClientSize = new Size(440, 160),
            StartPosition = FormStartPosition.CenterScreen
        };
        var edit = new TextBox { Text = "seed", Bounds = new Rectangle(24, 30, 390, 28) };
        var toggle = new CheckBox { Text = "TestToggle", AutoSize = true, Location = new Point(24, 86) };
        var indicator = new Panel {
            Bounds = new Rectangle(166, 64, 144, 72),
            BackColor = args[2] == "minimize" ? Color.DarkOrchid : Color.DodgerBlue
        };
        form.Controls.AddRange(new Control[] { edit, toggle, indicator });
        Action record = () => File.AppendAllText(args[1], edit.Text + "|" + toggle.Checked + "\n");
        edit.TextChanged += (sender, e) => record();
        toggle.CheckedChanged += (sender, e) => {
            indicator.BackColor = toggle.Checked ? Color.LimeGreen : Color.DodgerBlue;
            record();
        };
        form.Shown += (sender, e) => {
            if (args[2] == "minimize") form.WindowState = FormWindowState.Minimized;
            else { form.Activate(); edit.Focus(); }
            record();
        };
        var timer = new Timer { Interval = 60000 };
        timer.Tick += (sender, e) => form.Close();
        timer.Start();
        Application.Run(form);
    }
}
