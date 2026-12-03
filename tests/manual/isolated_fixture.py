# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Manual fixture window for isolated-desktop smoke checks."""

from __future__ import annotations

import tkinter as tk


def main():
    root = tk.Tk()
    root.title("CUA Isolated Fixture")
    root.geometry("640x320")
    editor = tk.Text(root, name="Editor")
    editor.pack(fill="both", expand=True)
    editor.focus_set()
    root.mainloop()


if __name__ == "__main__":
    main()
