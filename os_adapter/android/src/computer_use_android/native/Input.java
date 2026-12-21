// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
package org.openjiuwen.computeruse.android;

import android.graphics.Point;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyCharacterMap;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Locale;
import java.util.HashSet;

import static android.view.accessibility.AccessibilityNodeInfo.*;
import static org.openjiuwen.computeruse.android.Driver.reject;

/** A single checked input. Never replay a gesture, even if cleanup or observation fails. */
final class Input {
    private final Driver driver;
    private final JSONObject req;
    private Driver.Screen screen;
    private AccessibilityNodeInfo target;
    private boolean progressed;
    private long focusDeadline;

    Input(Driver driver, JSONObject request) {
        this.driver = driver;
        req = request;
    }

    JSONObject run() throws Exception {
        try {
            screen = driver.checked(req);
            if (req.has("node")) {
                target = driver.nodes.resolve(req.getString("node"), screen);
                if (!target.isEnabled()) throw reject("The requested control is disabled");
            }
            String route;
            String kind = req.getString("kind");
            String keyboard = null;
            if ("back".equals(kind)) {
                String before = driver.geometry(screen);
                if (before.contains("/ime")) keyboard = before;
            } else if (target != null && target.isEditable() && ("click".equals(kind) || "focus".equals(kind)
                    || "insert".equals(kind) || "replace".equals(kind))) {
                String before = driver.geometry(screen);
                if (!before.contains("/ime")) keyboard = before;
            }
            switch (kind) {
                case "home": key(KeyEvent.KEYCODE_HOME, 0); route = "home"; break;
                case "back": key(KeyEvent.KEYCODE_BACK, 0); route = "back"; break;
                case "key":
                    if (target != null) focus();
                    press(req.getString("key")); route = "key"; break;
                case "focus": focus(); route = "focus"; break;
                case "insert": route = edit(false); break;
                case "replace": route = edit(true); break;
                case "click": route = click(); break;
                case "gesture":
                    new Touch(driver, req, screen).perform(req.getJSONArray("tracks")); route = "touch"; break;
                case "drag":
                    new Touch(driver, req, screen).stroke(point(0), point(1), 420, 550, 120); route = "drag"; break;
                case "swipe": case "scroll": slide(); route = "swipe"; break;
                default: throw reject("Unsupported Android input");
            }
            if (keyboard != null) driver.motion = Motion.editor(screen, keyboard);
            return new JSONObject().put("route", route);
        } catch (Driver.Failure failure) {
            if (progressed && "none".equals(failure.effect)) {
                throw new Driver.Failure(failure.code, "partial", failure.getMessage());
            }
            throw failure;
        }
    }

    private void action(AccessibilityNodeInfo node, int action, Bundle arguments) throws Exception {
        driver.checked(req);
        if (!node.performAction(action, arguments)) throw reject("Android did not accept the node action");
        progressed = true;
    }

    private String click() throws Exception {
        int count = req.optInt("count", 1);
        if (count < 1 || count > 2) throw reject("Expected a single or double tap");
        if (target != null && count == 1) {
            // A label or icon often delegates activation to a containing row or button.
            AccessibilityNodeInfo receiver = target;
            while (receiver != null) {
                if (receiver.isClickable() && receiver.isEnabled()) {
                    action(receiver, ACTION_CLICK, null);
                    return "node click";
                }
                if (receiver.isScrollable()) break;
                receiver = receiver.getParent();
            }
        }
        Point p = point(0);
        new Touch(driver, req, screen).stroke(p, p, 40, 0, 0);
        progressed = true;
        if (count == 2) {
            SystemClock.sleep(55);
            driver.checked(req);
            if (target != null) target = driver.nodes.resolve(req.getString("node"), screen);
            p = point(0);
            new Touch(driver, req, screen).stroke(p, p, 40, 0, 0);
        }
        return "tap";
    }

    private AccessibilityNodeInfo focused() {
        AccessibilityNodeInfo owner = driver.ui.findFocus(FOCUS_INPUT);
        if (owner == null || owner.isEditable()
                || !"android.webkit.WebView".contentEquals(Nodes.string(owner.getClassName()))) return owner;
        // Android can return the host WebView for FOCUS_INPUT while Chromium
        // exposes the focused editor only as a virtual descendant of that host.
        if (target != null && target.isEditable() && target.refresh() && target.isFocused()) {
            AccessibilityNodeInfo parent = target.getParent();
            for (int i = 0; i < 128 && parent != null; ++i, parent = parent.getParent()) {
                if (parent.equals(owner)) return target;
            }
        }
        if (target != null) return owner;
        AccessibilityNodeInfo editor = focusedEditor(owner, new HashSet<>(), 0);
        return editor == null ? owner : editor;
    }

    private AccessibilityNodeInfo focusedEditor(AccessibilityNodeInfo parent,
                                               HashSet<AccessibilityNodeInfo> seen, int depth) {
        if (depth >= 128 || seen.size() >= 4096 || !seen.add(parent)) return null;
        if (parent.isFocused() && parent.isEditable()) return parent;
        for (int i = 0; i < parent.getChildCount() && seen.size() < 4096; ++i) {
            AccessibilityNodeInfo child = parent.getChild(i);
            if (child == null) continue;
            AccessibilityNodeInfo field = focusedEditor(child, seen, depth + 1);
            if (field != null) return field;
        }
        return null;
    }

    private void focus() throws Exception {
        if (target == null) throw reject("A specific element is required");
        if (target.equals(focused())) return;
        if (target.isEditable() && target.isClickable()) {
            action(target, ACTION_CLICK, null);
        } else {
            action(target, ACTION_FOCUS, null);
        }
        focusDeadline = SystemClock.uptimeMillis() + 1300;
        do {
            screen = driver.checked(req);
            target = driver.nodes.resolve(req.getString("node"), screen, focusDeadline);
            if (target.equals(focused())) return;
            SystemClock.sleep(35);
        } while (SystemClock.uptimeMillis() < focusDeadline);
        throw reject("The requested element did not acquire keyboard focus");
    }

    private void checkFocus(AccessibilityNodeInfo editor) throws Exception {
        // A WebView may briefly hand focus to its host while the keyboard attaches.
        // Wait only within the original focus action's deadline and only for this exact node.
        while (true) {
            Driver.Screen current = driver.checked(req);
            if (current.root == null || editor.getWindowId() != current.root.getWindowId()) {
                throw reject("The editor no longer owns the active window");
            }
            if (editor.equals(focused())) return;
            if (SystemClock.uptimeMillis() >= focusDeadline) throw reject("The keyboard focus changed before input");
            SystemClock.sleep(35);
        }
    }

    private String edit(boolean replace) throws Exception {
        if (target != null) {
            if (!target.isEditable() && !target.getActionList().contains(AccessibilityAction.ACTION_SET_TEXT)) {
                throw reject("The requested element is not editable");
            }
            focus();
        }
        AccessibilityNodeInfo editor = target != null ? target : focused();
        if (editor == null || !editor.refresh() || !editor.isEnabled()) throw reject("No active Android editor");
        checkFocus(editor);
        String text = req.getString("text");
        boolean canSet = editor.getActionList().contains(AccessibilityAction.ACTION_SET_TEXT);
        String old = editor.isShowingHintText() ? "" : Nodes.string(editor.getText());
        int first = editor.getTextSelectionStart(), last = editor.getTextSelectionEnd();
        if (!canSet || (!replace && !old.isEmpty()
                && (editor.isPassword() || first < 0 || last < 0 || Math.max(first, last) > old.length()))) {
            if (replace) throw reject("This editor does not support targeted replacement");
            if (!editor.isEditable()) throw reject("No active editable field");
            KeyEvent[] keys = KeyCharacterMap.load(KeyCharacterMap.VIRTUAL_KEYBOARD).getEvents(text.toCharArray());
            if (keys == null) throw reject("This keyboard cannot represent the requested text");
            for (KeyEvent event : keys) {
                if (event.getAction() == KeyEvent.ACTION_DOWN) checkFocus(editor);
                if (!driver.ui.injectInputEvent(event, true)) throw reject("Android rejected the key event");
                progressed = true;
            }
            return "keyboard";
        }
        int cursor = text.length();
        if (!replace && !old.isEmpty()) {
            cursor += Math.min(first, last);
            text = old.substring(0, Math.min(first, last)) + text + old.substring(Math.max(first, last));
        }
        Bundle args = new Bundle();
        args.putCharSequence(ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
        checkFocus(editor);
        action(editor, ACTION_SET_TEXT, args);
        // ACTION_SET_TEXT places the cursor at the end, including for a mid-string insertion.
        if (cursor < text.length() && editor.refresh() && text.equals(Nodes.string(editor.getText()))
                && editor.getActionList().contains(AccessibilityAction.ACTION_SET_SELECTION)) {
            Bundle caret = new Bundle();
            caret.putInt(ACTION_ARGUMENT_SELECTION_START_INT, cursor);
            caret.putInt(ACTION_ARGUMENT_SELECTION_END_INT, cursor);
            checkFocus(editor);
            action(editor, ACTION_SET_SELECTION, caret);
        }
        return "editor";
    }

    private Point point(int index) throws Exception {
        if (target != null) {
            Rect bounds = Nodes.bounds(target, screen);
            if (bounds.isEmpty()) throw reject("No visible point on the requested element");
            return new Point(bounds.centerX(), bounds.centerY());
        }
        return Touch.point(req.getJSONArray("points").get(index), driver, screen);
    }

    private void slide() throws Exception {
        boolean scroll = req.getString("kind").equals("scroll");
        String direction = req.getString("direction");
        int dx = "left".equals(direction) ? -1 : "right".equals(direction) ? 1 : 0;
        int dy = "up".equals(direction) ? -1 : "down".equals(direction) ? 1 : 0;
        if (dx == 0 && dy == 0) throw reject("Unknown swipe direction");
        int width = screen.size.x, height = screen.size.y;
        Point from, to;
        if (scroll) {
            Point[] ends = new Viewport(screen, dy != 0).scroll(target, point(0), dx + dy, req.getDouble("pages"));
            from = ends[0];
            to = ends[1];
        } else {
            from = new Point(width / 2 - dx * width / 4, height / 2 - dy * height / 4);
            to = new Point(width / 2 + dx * width / 4, height / 2 + dy * height / 4);
        }
        if (from.equals(to)) throw reject("No space for a swipe from this point");
        new Touch(driver, req, screen).stroke(from, to, scroll ? 300 : 240, 0, scroll ? 120 : 0);
    }

    private void press(String chord) throws Exception {
        String[] parts = chord.split("\\+");
        int meta = 0;
        for (int i = 0; i < parts.length - 1; ++i) {
            switch (parts[i]) {
                case "ctrl": meta |= KeyEvent.META_CTRL_ON; break;
                case "shift": meta |= KeyEvent.META_SHIFT_ON; break;
                case "alt": meta |= KeyEvent.META_ALT_ON; break;
                case "super": meta |= KeyEvent.META_META_ON; break;
                default: throw reject("Unknown Android modifier");
            }
        }
        String name = parts[parts.length - 1];
        String androidName;
        switch (name) {
            case "Return": androidName = "ENTER"; break;
            case "BackSpace": androidName = "DEL"; break;
            case "Delete": androidName = "FORWARD_DEL"; break;
            case "Home": androidName = "MOVE_HOME"; break;
            case "End": androidName = "MOVE_END"; break;
            case "Left": case "Right": case "Up": case "Down":
                androidName = "DPAD_" + name.toUpperCase(Locale.ROOT); break;
            case "super": androidName = "META_LEFT"; break;
            default:
                int punctuation = "-=[]\\;',./\u0060".indexOf(name);
                androidName = punctuation < 0 ? name.toUpperCase(Locale.ROOT)
                        : new String[]{"MINUS", "EQUALS", "LEFT_BRACKET", "RIGHT_BRACKET", "BACKSLASH",
                                "SEMICOLON", "APOSTROPHE", "COMMA", "PERIOD", "SLASH", "GRAVE"}[punctuation];
        }
        int code = KeyEvent.keyCodeFromString("KEYCODE_" + androidName);
        if (code == KeyEvent.KEYCODE_UNKNOWN) throw reject("Unknown Android key");
        key(code, meta);
    }

    private void key(int code, int meta) throws Exception {
        driver.checked(req);
        if (target != null) checkFocus(target);
        long now = SystemClock.uptimeMillis();
        KeyEvent down = new KeyEvent(now, now, KeyEvent.ACTION_DOWN, code, 0, meta,
                KeyCharacterMap.VIRTUAL_KEYBOARD, 0, 0, InputDevice.SOURCE_KEYBOARD);
        if (!driver.ui.injectInputEvent(down, true)) throw reject("Android rejected key down");
        progressed = true;
        if (!driver.ui.injectInputEvent(KeyEvent.changeAction(down, KeyEvent.ACTION_UP), true)) {
            throw new Driver.Failure("execution_unknown", "possible", "Android key release unconfirmed");
        }
    }
}
