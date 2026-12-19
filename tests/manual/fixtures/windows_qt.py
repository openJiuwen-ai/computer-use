# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Disposable Qt 6 shared-HWND fixture. Requires PySide6-Essentials."""

import json
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QVBoxLayout, QWidget

folder = Path(sys.argv[1])
application = QApplication([])
window = QWidget()
window.setWindowTitle(sys.argv[2])
layout = QVBoxLayout(window)
counts = {"right": 0, "left": 0, "double": 0, "adjacent": 0, "submitted": 0}


def count(key):
    counts[key] += 1


class Button(QPushButton):
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            count("right")
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        count("double")
        super().mouseDoubleClickEvent(event)


primary = Button("Primary")
primary.setAccessibleName("Primary action")
primary.clicked.connect(lambda: count("left"))
other = QPushButton("Adjacent")
other.clicked.connect(lambda: count("adjacent"))
editor = QLineEdit()
editor.setAccessibleName("Search field")
editor.returnPressed.connect(lambda: count("submitted"))
neighbor = QLineEdit("neighbor")
neighbor.setAccessibleName("Neighbor field")
# A real text-edit callback transfers *local* focus before the next WM_CHAR.
editor.textEdited.connect(lambda text: neighbor.setFocus() if text.endswith("#") else None)
for widget in (primary, other, editor, neighbor):
    layout.addWidget(widget)
overlap = QWidget()
overlap.setFixedHeight(42)
for label in ("Covered action", "Covering action"):
    button = Button(label, overlap)
    button.setGeometry(0, 0, 230, 38)
    button.clicked.connect(lambda: count("adjacent"))
layout.addWidget(overlap)
window.setGeometry(74, 90, 430, 320)
window.show()
neighbor.setFocus()


def record():
    state = dict(
        hwnd=int(window.winId()),
        **counts,
        text=editor.text(),
        neighbor=neighbor.text(),
        focused=window.focusWidget() is editor,
    )
    try:
        (folder / "state").write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass


timer = QTimer()
timer.timeout.connect(record)
timer.start(40)
application.exec()
